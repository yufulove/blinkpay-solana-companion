"""Solana Mainnet JSON-RPC client (Token/Token-2022 inspection, whale accounts, and wire tx builder)."""

from __future__ import annotations

import base64
import logging
import struct
from dataclasses import dataclass
from typing import Any, Dict, List, Literal, Optional, Tuple

import httpx

from app.cache import SQLiteTTLCache
from app.config import (
    MEMO_PROGRAM_ID,
    SPL_TOKEN_PROGRAM_ID,
    SYSTEM_PROGRAM_ID,
    TOKEN_2022_PROGRAM_ID,
    Settings,
)
from app.schemas import TokenExtensionInfo

logger = logging.getLogger(__name__)

_B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B58_MAP = {ch: idx for idx, ch in enumerate(_B58_ALPHABET)}


def b58decode(value: str) -> bytes:
    """Decode a Base58 string into raw bytes, preserving leading zero bytes."""
    if not value:
        raise ValueError("Empty Base58 string.")
    num = 0
    for ch in value:
        if ch not in _B58_MAP:
            raise ValueError(f"Invalid Base58 character: '{ch}'")
        num = num * 58 + _B58_MAP[ch]

    leading_zeros = 0
    for ch in value:
        if ch == "1":
            leading_zeros += 1
        else:
            break

    raw = b"" if num == 0 else num.to_bytes((num.bit_length() + 7) // 8, "big")
    return (b"\x00" * leading_zeros) + raw


def is_valid_solana_pubkey(address: str) -> bool:
    """Return True if address is a valid 32-byte Base58 Solana public key."""
    if not address or not (32 <= len(address) <= 44):
        return False
    try:
        return len(b58decode(address)) == 32
    except ValueError:
        return False


def _encode_compact_u16(value: int) -> bytes:
    """Encode integer as Solana compact-u16 wire format."""
    if value < 0 or value > 0xFFFF:
        raise ValueError(f"Value out of compact-u16 range: {value}")
    out = bytearray()
    rem = value
    while True:
        elem = rem & 0x7F
        rem >>= 7
        if rem == 0:
            out.append(elem)
            break
        out.append(elem | 0x80)
    return bytes(out)


def build_unsigned_solana_tx_base64(
    payer_pubkey: str,
    recent_blockhash: str,
    memo_text: str,
    recipient_pubkey: Optional[str] = None,
    lamports: int = 0,
) -> str:
    """
    Build a genuine binary-serialized unsigned Solana Legacy Transaction (base64)
    containing an optional SystemProgram.Transfer instruction + SPL Memo v2 instruction.
    """
    payer_bytes = b58decode(payer_pubkey)
    blockhash_bytes = b58decode(recent_blockhash)
    memo_prog_bytes = b58decode(MEMO_PROGRAM_ID)

    if len(payer_bytes) != 32 or len(blockhash_bytes) != 32:
        raise ValueError("Payer pubkey and recent blockhash must decode to 32 bytes.")

    account_keys: List[bytes] = [payer_bytes]
    num_readonly_unsigned = 0
    instructions: List[Tuple[int, List[int], bytes]] = []

    has_transfer = (
        recipient_pubkey is not None
        and lamports > 0
        and recipient_pubkey != payer_pubkey
    )

    if has_transfer and recipient_pubkey is not None:
        recipient_bytes = b58decode(recipient_pubkey)
        if len(recipient_bytes) != 32:
            raise ValueError("Recipient pubkey must decode to 32 bytes.")
        sys_prog_bytes = b58decode(SYSTEM_PROGRAM_ID)

        # Account order: [0: payer (signer, writable), 1: recipient (writable), 2: system_program (readonly), 3: memo_program (readonly)]
        account_keys.extend([recipient_bytes, sys_prog_bytes, memo_prog_bytes])
        num_readonly_unsigned = 2

        # SystemInstruction::Transfer = u32 LE index 2 + u64 LE lamports
        transfer_data = struct.pack("<IQ", 2, int(lamports))
        instructions.append((2, [0, 1], transfer_data))
        memo_prog_idx = 3
    else:
        # Account order: [0: payer (signer, writable), 1: memo_program (readonly)]
        account_keys.append(memo_prog_bytes)
        num_readonly_unsigned = 1
        memo_prog_idx = 1

    memo_bytes = memo_text.encode("utf-8")[:512]
    instructions.append((memo_prog_idx, [0], memo_bytes))

    # Message Header: [num_required_signatures=1, num_readonly_signed=0, num_readonly_unsigned]
    msg = bytearray([1, 0, num_readonly_unsigned])
    msg.extend(_encode_compact_u16(len(account_keys)))
    for key in account_keys:
        msg.extend(key)
    msg.extend(blockhash_bytes)

    msg.extend(_encode_compact_u16(len(instructions)))
    for prog_idx, acct_indices, data in instructions:
        msg.append(prog_idx)
        msg.extend(_encode_compact_u16(len(acct_indices)))
        for idx in acct_indices:
            msg.append(idx)
        msg.extend(_encode_compact_u16(len(data)))
        msg.extend(data)

    # Unsigned Transaction: 1 signature slot of 64 zero bytes + Message
    tx = bytearray(_encode_compact_u16(1))
    tx.extend(b"\x00" * 64)
    tx.extend(msg)
    return base64.b64encode(bytes(tx)).decode("ascii")


@dataclass
class MintAccountInspection:
    """Parsed on-chain Solana mint account inspection."""

    program_type: Literal["SPL Token", "Token-2022"]
    program_id: str
    decimals: int
    total_supply_ui: float
    mint_authority: Optional[str]
    freeze_authority: Optional[str]
    extensions: TokenExtensionInfo
    rpc_endpoint_used: str


class SolanaRPCClient:
    """Async Solana Mainnet JSON-RPC client with primary/fallback failover and TTL caching."""

    def __init__(
        self,
        settings: Settings,
        cache: SQLiteTTLCache,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self._settings = settings
        self._cache = cache
        self._external_client = http_client

    @property
    def rpc_urls(self) -> List[str]:
        urls = [self._settings.solana_rpc_primary]
        if (
            self._settings.solana_rpc_fallback
            and self._settings.solana_rpc_fallback not in urls
        ):
            urls.append(self._settings.solana_rpc_fallback)
        return urls

    async def _rpc_call(
        self,
        method: str,
        params: List[Any],
        cache_ttl_sec: Optional[int] = None,
    ) -> Tuple[Any, str]:
        cache_key = f"solrpc:{method}:{params}"
        if cache_ttl_sec:
            cached = self._cache.get(cache_key, allow_stale=False)
            if cached is not None and isinstance(cached, dict) and "_result" in cached:
                return cached["_result"], str(cached.get("_rpc", "cached"))

        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        owns_client = self._external_client is None
        client = self._external_client or httpx.AsyncClient(timeout=self._settings.http_timeout_sec)
        last_error: Optional[str] = None

        try:
            for url in self.rpc_urls:
                try:
                    resp = await client.post(
                        url,
                        json=payload,
                        headers={"Content-Type": "application/json"},
                    )
                    resp.raise_for_status()
                    body = resp.json()
                    if "error" in body and body["error"]:
                        err_msg = str(body["error"])
                        last_error = f"{url} -> {err_msg}"
                        logger.info("RPC %s returned error on %s: %s", method, url, err_msg)
                        continue
                    result = body.get("result")
                    if cache_ttl_sec and result is not None:
                        self._cache.set(
                            cache_key,
                            {"_result": result, "_rpc": url},
                            ttl_seconds=cache_ttl_sec,
                        )
                    return result, url
                except (httpx.HTTPError, ValueError) as exc:
                    last_error = f"{url} -> {exc}"
                    logger.warning("Solana RPC %s failed on %s: %s", method, url, exc)
        finally:
            if owns_client:
                await client.aclose()

        if cache_ttl_sec:
            stale = self._cache.get(cache_key, allow_stale=True)
            if stale is not None and isinstance(stale, dict) and "_result" in stale:
                return stale["_result"], f"{stale.get('_rpc', 'cache')}_stale"

        raise RuntimeError(f"All Solana RPC endpoints failed for {method}: {last_error}")

    @staticmethod
    def parse_extensions(raw_extensions: Optional[List[Dict[str, Any]]]) -> TokenExtensionInfo:
        """Parse Token-2022 extension list from jsonParsed getAccountInfo."""
        info = TokenExtensionInfo()
        if not raw_extensions:
            return info

        names: List[str] = []
        for ext in raw_extensions:
            ext_name = str(ext.get("extension") or "")
            if not ext_name:
                continue
            names.append(ext_name)
            state = ext.get("state") or {}

            if ext_name == "transferFeeConfig":
                newer = state.get("newerTransferFee") or state.get("olderTransferFee") or {}
                bps = int(newer.get("transferFeeBasisPoints") or 0)
                info.has_transfer_fee = bps > 0
                info.transfer_fee_bps = bps
                info.transfer_fee_pct = round(bps / 100.0, 4)
                max_fee = newer.get("maximumFee")
                info.maximum_fee_raw = str(max_fee) if max_fee is not None else None
                info.transfer_fee_authority = state.get("transferFeeConfigAuthority")
            elif ext_name == "permanentDelegate":
                delegate = state.get("delegate")
                if delegate:
                    info.permanent_delegate = str(delegate)
            elif ext_name == "nonTransferable":
                info.non_transferable = True
            elif ext_name == "transferHook":
                hook_prog = state.get("programId")
                if hook_prog:
                    info.transfer_hook_program = str(hook_prog)
            elif ext_name == "defaultAccountState":
                if str(state.get("state", "")).lower() == "frozen":
                    info.default_account_frozen = True

        info.detected_extensions = names
        return info

    async def inspect_mint_account(self, mint_address: str) -> MintAccountInspection:
        """Inspect Solana SPL Token or Token-2022 mint account via getAccountInfo (jsonParsed)."""
        result, rpc_used = await self._rpc_call(
            "getAccountInfo",
            [mint_address, {"encoding": "jsonParsed"}],
            cache_ttl_sec=self._settings.info_cache_ttl_sec,
        )
        value = (result or {}).get("value")
        if not value:
            raise LookupError(f"Mint account '{mint_address}' not found on Solana Mainnet.")

        owner = str(value.get("owner") or SPL_TOKEN_PROGRAM_ID)
        program_type: Literal["SPL Token", "Token-2022"] = (
            "Token-2022" if owner == TOKEN_2022_PROGRAM_ID else "SPL Token"
        )

        parsed = ((value.get("data") or {}).get("parsed") or {})
        info = parsed.get("info") or {}
        decimals = int(info.get("decimals") if info.get("decimals") is not None else 6)
        raw_supply = str(info.get("supply") or "0")
        try:
            total_supply_ui = int(raw_supply) / (10**decimals) if decimals >= 0 else 0.0
        except ValueError:
            total_supply_ui = 0.0

        extensions = self.parse_extensions(info.get("extensions"))

        return MintAccountInspection(
            program_type=program_type,
            program_id=owner,
            decimals=decimals,
            total_supply_ui=total_supply_ui,
            mint_authority=info.get("mintAuthority"),
            freeze_authority=info.get("freezeAuthority"),
            extensions=extensions,
            rpc_endpoint_used=rpc_used,
        )

    async def get_largest_accounts_concentration(
        self, mint_address: str, total_supply_ui: float
    ) -> Optional[Tuple[float, float]]:
        """
        Attempt getTokenLargestAccounts via Solana RPC to compute exact Top-5 and Top-10 whale share.
        Returns None cleanly when free public RPC nodes block/rate-limit mega-cap mint scans.
        """
        if total_supply_ui <= 0:
            return None
        try:
            result, _ = await self._rpc_call(
                "getTokenLargestAccounts",
                [mint_address],
                cache_ttl_sec=self._settings.info_cache_ttl_sec,
            )
            accounts = (result or {}).get("value") or []
            if not accounts:
                return None
            amounts: List[float] = []
            for entry in accounts:
                ui_val = entry.get("uiAmount")
                if ui_val is None and entry.get("uiAmountString") is not None:
                    try:
                        ui_val = float(entry["uiAmountString"])
                    except ValueError:
                        ui_val = 0.0
                amounts.append(float(ui_val or 0.0))

            top_5 = min(100.0, round((sum(amounts[:5]) / total_supply_ui) * 100.0, 2))
            top_10 = min(100.0, round((sum(amounts[:10]) / total_supply_ui) * 100.0, 2))
            return top_5, top_10
        except RuntimeError as exc:
            logger.info(
                "Solana RPC getTokenLargestAccounts restricted for %s (using CoinGecko Onchain fallback): %s",
                mint_address,
                exc,
            )
            return None

    async def get_latest_blockhash(self) -> str:
        """Fetch finalized recentBlockhash from Solana Mainnet for Action transaction construction."""
        result, _ = await self._rpc_call(
            "getLatestBlockhash",
            [{"commitment": "finalized"}],
            cache_ttl_sec=15,
        )
        blockhash = ((result or {}).get("value") or {}).get("blockhash")
        if not blockhash:
            raise RuntimeError("Solana RPC returned empty recentBlockhash.")
        return str(blockhash)

"""Cross-token consumer bill split & Solana Pay calculator with CoinGecko slippage/volatility buffer."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from decimal import Decimal, ROUND_UP
from typing import List, Literal, Optional, Tuple
from urllib.parse import quote

from app.coingecko_client import CoinGeckoOnchainClient
from app.config import USDC_MINT, WRAPPED_SOL_MINT
from app.qr_svg import render_solana_pay_qr_svg
from app.schemas import SplitBillRequest, SplitBillResponse, SplitTokenQuote
from app.solana_rpc import SolanaRPCClient, is_valid_solana_pubkey


def compute_protection_buffer_bps(
    is_direct_usdc: bool,
    per_person_usd: float,
    reserve_in_usd: float,
    dex_fee_pct: float,
    price_change_h1_pct: float,
    token_2022_tax_bps: int,
    extra_safety_buffer_bps: int,
) -> Tuple[int, int, int, int, int]:
    """
    Calculate exact basis-point buffers so the bill organizer is protected against
    DEX swap slippage, short-term volatility, and Token-2022 transfer fees.
    Returns (dex_slippage_bps, volatility_bps, tax_bps, extra_bps, total_bps).
    """
    if is_direct_usdc:
        return (0, 0, 0, 0, 0)

    one_side = max(reserve_in_usd / 2.0, 1.0)
    impact_bps = int(round((per_person_usd / (one_side + per_person_usd)) * 10_000))
    lp_fee_bps = int(round(dex_fee_pct * 100))
    dex_slippage_bps = min(1500, max(10, impact_bps + lp_fee_bps))

    abs_h1 = abs(price_change_h1_pct)
    volatility_bps = min(400, max(15, int(round(abs_h1 * 25.0))))

    tax_bps = max(0, int(token_2022_tax_bps))
    extra_bps = max(0, int(extra_safety_buffer_bps))

    total_bps = dex_slippage_bps + volatility_bps + tax_bps + extra_bps
    return (dex_slippage_bps, volatility_bps, tax_bps, extra_bps, total_bps)


def format_solana_pay_amount(raw_amount: float, decimals: int) -> Tuple[float, str]:
    """Format token amount cleanly according to SPL decimals without scientific notation."""
    capped_decimals = max(2, min(int(decimals), 8))
    quant = Decimal("1").scaleb(-capped_decimals)
    dec_val = Decimal(str(max(raw_amount, 0.0))).quantize(quant, rounding=ROUND_UP)
    formatted = format(dec_val.normalize(), "f")
    if "." in formatted:
        formatted = formatted.rstrip("0").rstrip(".")
    return float(dec_val), formatted


def build_solana_pay_uri(
    recipient_wallet: str,
    formatted_amount: str,
    mint_address: str,
    is_native_sol: bool,
    label: str,
    message: str,
    memo: str,
) -> str:
    """
    Construct a spec-compliant Solana Pay transfer request URI:
    solana:<recipient>?amount=<amount>[&spl-token=<mint>]&label=...&message=...&memo=...
    """
    if not is_valid_solana_pubkey(recipient_wallet):
        raise ValueError(f"Invalid Solana recipient wallet address: '{recipient_wallet}'")

    params: List[str] = [f"amount={formatted_amount}"]
    if not is_native_sol:
        params.append(f"spl-token={mint_address}")
    params.append(f"label={quote(label, safe='')}")
    params.append(f"message={quote(message, safe='')}")
    params.append(f"memo={quote(memo, safe='')}")
    return f"solana:{recipient_wallet}?{'&'.join(params)}"


class SplitPayService:
    """Live multi-token bill split pricing & Solana Pay QR code generator."""

    def __init__(self, cg_client: CoinGeckoOnchainClient, rpc_client: SolanaRPCClient) -> None:
        self._cg = cg_client
        self._rpc = rpc_client

    async def _quote_single_token(
        self,
        token_query: str,
        per_person_usd: float,
        recipient_wallet: str,
        title: str,
        split_ways: int,
        memo_tag: str,
        extra_buffer_bps: int,
    ) -> SplitTokenQuote:
        cleaned = token_query.strip()
        upper = cleaned.upper()
        is_native_sol = upper == "SOL" or cleaned == WRAPPED_SOL_MINT

        resolved = await self._cg.resolve_token_and_pool(cleaned)
        mint = resolved.mint_address
        is_usdc = mint == USDC_MINT

        mint_info = await self._rpc.inspect_mint_account(mint)
        tax_bps = mint_info.extensions.transfer_fee_bps

        # Guard USDC near $1.00 while still reporting live CoinGecko pool price
        live_price = resolved.market.price_usd if resolved.market.price_usd > 0 else (1.0 if is_usdc else 0.0)
        if live_price <= 0:
            raise LookupError(f"Live USD price unavailable for token '{cleaned}'.")

        dex_bps, vol_bps, t22_bps, usr_bps, total_bps = compute_protection_buffer_bps(
            is_direct_usdc=is_usdc,
            per_person_usd=per_person_usd,
            reserve_in_usd=resolved.market.reserve_in_usd,
            dex_fee_pct=resolved.market.dex_fee_pct,
            price_change_h1_pct=resolved.market.price_change_h1_pct,
            token_2022_tax_bps=tax_bps,
            extra_safety_buffer_bps=extra_buffer_bps,
        )

        # If Token-2022 deducts t22_bps on transfer, divide by (1 - tax_rate) for exact net delivery
        non_tax_bps = dex_bps + vol_bps + usr_bps
        protected_usd = per_person_usd * (1.0 + non_tax_bps / 10_000.0)
        if t22_bps > 0 and t22_bps < 9500:
            protected_usd = protected_usd / (1.0 - t22_bps / 10_000.0)

        raw_token_amount = protected_usd / live_price
        decimals = 9 if is_native_sol else mint_info.decimals
        exact_amt, formatted_amt = format_solana_pay_amount(raw_token_amount, decimals)

        display_symbol = "SOL" if is_native_sol else resolved.symbol
        display_name = "Solana (Native)" if is_native_sol else resolved.name
        prog_label: Literal["Native SOL", "SPL Token", "Token-2022"] = (
            "Native SOL" if is_native_sol else mint_info.program_type
        )

        msg = f"{title} (1/{split_ways} share = ${per_person_usd:.2f} USD via {display_symbol})"
        uri = build_solana_pay_uri(
            recipient_wallet=recipient_wallet,
            formatted_amount=formatted_amt,
            mint_address=mint,
            is_native_sol=is_native_sol,
            label=f"BlinkPay: {title}",
            message=msg,
            memo=memo_tag,
        )
        qr_svg = render_solana_pay_qr_svg(uri)

        if is_usdc:
            note = "Direct 1:1 USDC settlement — 0 bps slippage/volatility buffer needed."
        elif t22_bps > 0:
            note = (
                f"Includes +{total_bps / 100:.2f}% protection (+{t22_bps} bps Token-2022 tax + "
                f"{dex_bps + vol_bps + usr_bps} bps liquidity/volatility guard) to guarantee ${per_person_usd:.2f} net."
            )
        else:
            note = (
                f"Includes +{total_bps / 100:.2f}% buffer ({dex_bps} bps pool impact + "
                f"{vol_bps} bps 1h volatility + {usr_bps} bps safety margin) so organizer nets >= ${per_person_usd:.2f}."
            )

        return SplitTokenQuote(
            query_token=cleaned,
            symbol=display_symbol,
            name=display_name,
            mint_address=mint,
            is_native_sol=is_native_sol,
            decimals=decimals,
            image_url=resolved.image_url,
            program_type=prog_label,
            live_price_usd=round(live_price, 8),
            pool_reserve_usd=round(resolved.market.reserve_in_usd, 2),
            price_change_h1_pct=round(resolved.market.price_change_h1_pct, 3),
            dex_slippage_bps=dex_bps,
            volatility_buffer_bps=vol_bps,
            token_2022_tax_bps=t22_bps,
            extra_buffer_bps=usr_bps,
            total_buffer_bps=total_bps,
            target_share_usd=round(per_person_usd, 2),
            protected_usd_value=round(protected_usd, 2),
            exact_token_amount=exact_amt,
            formatted_token_amount=formatted_amt,
            solana_pay_uri=uri,
            qr_svg=qr_svg,
            settlement_note=note,
        )

    async def calculate_split(
        self, req: SplitBillRequest, base_url: str = "http://127.0.0.1:8093"
    ) -> SplitBillResponse:
        if not is_valid_solana_pubkey(req.recipient_wallet):
            raise ValueError(
                f"Recipient address '{req.recipient_wallet}' is not a valid 32-byte Base58 Solana wallet."
            )

        per_person_usd = round(req.total_bill_usd / req.split_ways, 2)
        short_slug = "".join(ch for ch in req.title.upper() if ch.isalnum())[:10] or "SPLIT"
        memo_tag = f"BLINKPAY-{short_slug}-{req.split_ways}W"

        tasks = [
            self._quote_single_token(
                token_query=tok,
                per_person_usd=per_person_usd,
                recipient_wallet=req.recipient_wallet,
                title=req.title,
                split_ways=req.split_ways,
                memo_tag=memo_tag,
                extra_buffer_bps=req.extra_safety_buffer_bps,
            )
            for tok in req.accepted_tokens
        ]
        quotes = await asyncio.gather(*tasks)

        blink_url = (
            f"{base_url.rstrip('/')}/api/actions/pay-split"
            f"?recipient={req.recipient_wallet}"
            f"&title={quote(req.title, safe='')}"
            f"&split_usd={per_person_usd:.2f}"
        )

        lines = [
            f"⚡ BlinkPay Split Request: {req.title}",
            f"Total: ${req.total_bill_usd:,.2f} ÷ {req.split_ways} people = ${per_person_usd:,.2f} / person",
            f"Recipient: {req.recipient_wallet[:6]}...{req.recipient_wallet[-6:]}",
            "Accepted Cross-Token Options (CoinGecko Live Priced):",
        ]
        for q in quotes:
            buf_label = "0 bps" if q.total_buffer_bps == 0 else f"+{q.total_buffer_bps} bps guard"
            lines.append(f"  • {q.formatted_token_amount} {q.symbol} ({buf_label})")
        lines.append(f"🔗 Pay via Solana Blink: {blink_url}")

        return SplitBillResponse(
            title=req.title,
            total_bill_usd=round(req.total_bill_usd, 2),
            split_ways=req.split_ways,
            per_person_usd=per_person_usd,
            recipient_wallet=req.recipient_wallet,
            memo_tag=memo_tag,
            quotes=list(quotes),
            blink_pay_action_url=blink_url,
            shareable_summary_text="\n".join(lines),
            generated_at_iso=datetime.now(timezone.utc).isoformat(),
        )

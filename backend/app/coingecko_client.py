"""CoinGecko API v3 Onchain DEX client with automatic GeckoTerminal v2 fallback and SQLite TTL cache."""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.cache import SQLiteTTLCache
from app.config import KNOWN_SOLANA_TOKENS, Settings
from app.schemas import PoolMarketSnapshot, TrendingTokenItem

logger = logging.getLogger(__name__)

_BASE58_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
_FEE_RE = re.compile(r"(\d+(?:\.\d+)?)%")


def _safe_float(val: Any, default: float = 0.0) -> float:
    if val is None or val == "":
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _safe_optional_float(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _extract_dex_fee_pct(pool_name: str) -> float:
    match = _FEE_RE.search(pool_name or "")
    if match:
        parsed = _safe_float(match.group(1), 0.25)
        if 0.005 <= parsed <= 5.0:
            return parsed
    return 0.25


@dataclass
class ResolvedTokenPool:
    """Normalized token + best Solana DEX pool returned from CoinGecko Onchain."""

    mint_address: str
    symbol: str
    name: str
    decimals: int
    image_url: Optional[str]
    coingecko_coin_id: Optional[str]
    market: PoolMarketSnapshot
    spoof_warning: Optional[str] = None


class CoinGeckoOnchainClient:
    """Async client for CoinGecko Onchain DEX API with keyless GeckoTerminal v2 fallback."""

    def __init__(
        self,
        settings: Settings,
        cache: SQLiteTTLCache,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self._settings = settings
        self._cache = cache
        self._external_client = http_client
        self._sem = asyncio.Semaphore(2)

    @property
    def mode_label(self) -> str:
        if self._settings.coingecko_api_key:
            return "coingecko_pro_onchain" if self._settings.coingecko_pro else "coingecko_demo_onchain"
        return "coingecko_onchain_public_v2"

    async def _fetch_json(
        self,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        ttl_sec: Optional[int] = None,
    ) -> Tuple[Dict[str, Any], str]:
        """Fetch JSON from CoinGecko Onchain (when API key set) with seamless GeckoTerminal v2 fallback."""
        clean_path = path if path.startswith("/") else f"/{path}"
        query_key = "&".join(f"{k}={v}" for k, v in sorted((params or {}).items()))
        cache_key = f"cg:{clean_path}?{query_key}"

        cached = self._cache.get(cache_key, allow_stale=False)
        if cached is not None and isinstance(cached, dict) and "_payload" in cached:
            return cached["_payload"], f"{cached.get('_source', self.mode_label)} (cached)"

        ttl = ttl_sec if ttl_sec is not None else self._settings.pool_cache_ttl_sec
        attempts: List[Tuple[str, str, Dict[str, str]]] = []

        if self._settings.coingecko_api_key:
            header_name = (
                "x-cg-pro-api-key" if self._settings.coingecko_pro else "x-cg-demo-api-key"
            )
            attempts.append(
                (
                    f"{self._settings.coingecko_onchain_base}{clean_path}",
                    "coingecko_api_v3_onchain",
                    {
                        "Accept": "application/json",
                        header_name: self._settings.coingecko_api_key,
                    },
                )
            )

        attempts.append(
            (
                f"{self._settings.geckoterminal_base}{clean_path}",
                "geckoterminal_onchain_v2",
                {"Accept": "application/json;version=20230302"},
            )
        )

        last_error: Optional[Exception] = None
        owns_client = self._external_client is None
        client = self._external_client or httpx.AsyncClient(timeout=self._settings.http_timeout_sec)

        try:
            for url, source_label, headers in attempts:
                try:
                    async with self._sem:
                        resp = await client.get(url, params=params, headers=headers)
                    if owns_client and resp.status_code == 429:
                        for delay in (2.5, 5.0, 9.0):
                            logger.warning("Rate limited (429) on %s; backing off %.1fs", url, delay)
                            await asyncio.sleep(delay)
                            async with self._sem:
                                resp = await client.get(url, params=params, headers=headers)
                            if resp.status_code != 429:
                                break
                    if resp.status_code == 404:
                        return {"data": None}, source_label
                    resp.raise_for_status()
                    payload = resp.json()
                    self._cache.set(
                        cache_key,
                        {"_payload": payload, "_source": source_label},
                        ttl_seconds=ttl,
                    )
                    return payload, source_label
                except (httpx.HTTPError, ValueError) as exc:
                    last_error = exc
                    logger.warning("CoinGecko endpoint attempt failed (%s): %s", url, exc)
        finally:
            if owns_client:
                await client.aclose()

        stale = self._cache.get(cache_key, allow_stale=True)
        if stale is not None and isinstance(stale, dict) and "_payload" in stale:
            logger.info("Serving stale cached response for %s after upstream error", clean_path)
            return stale["_payload"], f"{stale.get('_source', 'cache')}_stale"

        raise RuntimeError(f"Failed to query CoinGecko Onchain API for {clean_path}: {last_error}")

    @staticmethod
    def _index_included_tokens(included: Optional[List[Dict[str, Any]]]) -> Dict[str, Dict[str, Any]]:
        token_map: Dict[str, Dict[str, Any]] = {}
        for item in included or []:
            if item.get("type") == "token":
                item_id = str(item.get("id", ""))
                attrs = item.get("attributes") or {}
                token_map[item_id] = attrs
                addr = attrs.get("address")
                if addr:
                    token_map[str(addr)] = attrs
        return token_map

    def _parse_pool_candidate(
        self,
        pool_obj: Dict[str, Any],
        token_map: Dict[str, Dict[str, Any]],
        source_label: str,
        preferred_mint: Optional[str] = None,
        preferred_symbol: Optional[str] = None,
    ) -> Optional[ResolvedTokenPool]:
        attrs = pool_obj.get("attributes") or {}
        rels = pool_obj.get("relationships") or {}

        base_id = ((rels.get("base_token") or {}).get("data") or {}).get("id", "")
        quote_id = ((rels.get("quote_token") or {}).get("data") or {}).get("id", "")
        dex_id = ((rels.get("dex") or {}).get("data") or {}).get("id", "solana-dex")

        base_mint = base_id.replace("solana_", "", 1) if base_id else ""
        quote_mint = quote_id.replace("solana_", "", 1) if quote_id else ""

        base_meta = token_map.get(base_id) or token_map.get(base_mint) or {}
        quote_meta = token_map.get(quote_id) or token_map.get(quote_mint) or {}

        use_quote = False
        if preferred_mint:
            if quote_mint == preferred_mint and base_mint != preferred_mint:
                use_quote = True
        elif preferred_symbol:
            ps = preferred_symbol.upper()
            base_sym = str(base_meta.get("symbol", "")).upper()
            quote_sym = str(quote_meta.get("symbol", "")).upper()
            if quote_sym == ps and base_sym != ps:
                use_quote = True

        target_mint = quote_mint if use_quote else base_mint
        target_meta = quote_meta if use_quote else base_meta
        price_usd = _safe_float(
            attrs.get("quote_token_price_usd") if use_quote else attrs.get("base_token_price_usd")
        )
        reserve_usd = _safe_float(attrs.get("reserve_in_usd"))
        if not target_mint or price_usd <= 0:
            return None

        vol_obj = attrs.get("volume_usd") or {}
        volume_24h = _safe_float(vol_obj.get("h24"))
        pct_obj = attrs.get("price_change_percentage") or {}
        h1_pct = _safe_float(pct_obj.get("h1"))
        h24_pct = _safe_float(pct_obj.get("h24"))

        tx_24h = (attrs.get("transactions") or {}).get("h24") or {}
        buys_24h = int(tx_24h.get("buys") or 0)
        sells_24h = int(tx_24h.get("sells") or 0)

        pool_name = str(attrs.get("name") or f"{target_meta.get('symbol', 'TOKEN')} Pool")
        symbol = str(target_meta.get("symbol") or pool_name.split("/")[0].strip() or "UNKNOWN")
        name = str(target_meta.get("name") or symbol)
        decimals = int(target_meta.get("decimals") if target_meta.get("decimals") is not None else 6)
        img = target_meta.get("image_url")
        if img == "missing.png":
            img = None

        snapshot = PoolMarketSnapshot(
            pool_address=str(attrs.get("address") or ""),
            pool_name=pool_name,
            dex_id=str(dex_id),
            price_usd=price_usd,
            reserve_in_usd=reserve_usd,
            volume_24h_usd=volume_24h,
            fdv_usd=_safe_optional_float(attrs.get("fdv_usd")),
            market_cap_usd=_safe_optional_float(attrs.get("market_cap_usd")),
            price_change_h1_pct=h1_pct,
            price_change_h24_pct=h24_pct,
            buys_24h=buys_24h,
            sells_24h=sells_24h,
            dex_fee_pct=_extract_dex_fee_pct(pool_name),
            pool_created_at=attrs.get("pool_created_at"),
            data_source=source_label,
        )

        return ResolvedTokenPool(
            mint_address=target_mint,
            symbol=symbol,
            name=name,
            decimals=decimals,
            image_url=img,
            coingecko_coin_id=target_meta.get("coingecko_coin_id"),
            market=snapshot,
        )

    @staticmethod
    def _rank_score(candidate: ResolvedTokenPool) -> float:
        """Rank pools by verified status + active volume + real reserve depth to avoid phantom-TVL spoofs."""
        verified_bonus = 5_000_000.0 if candidate.coingecko_coin_id else 0.0
        effective_depth = min(
            candidate.market.reserve_in_usd,
            max(candidate.market.volume_24h_usd * 25.0, 2_500.0),
        )
        return verified_bonus + effective_depth + (candidate.market.volume_24h_usd * 0.5)

    async def resolve_token_and_pool(self, query: str) -> ResolvedTokenPool:
        """Resolve a symbol, token mint address, or DEX pool address into live Solana pool + token data."""
        cleaned = query.strip()
        if not cleaned:
            raise ValueError("Token query cannot be empty.")

        upper = cleaned.upper()
        canonical = KNOWN_SOLANA_TOKENS.get(upper)
        target_mint: Optional[str] = canonical["mint"] if canonical else None
        preferred_symbol: Optional[str] = canonical["symbol"] if canonical else None

        if target_mint is None and _BASE58_RE.match(cleaned):
            # Step 1: Try as Solana token mint address
            payload, src = await self._fetch_json(
                f"/networks/solana/tokens/{cleaned}/pools",
                params={"include": "base_token,quote_token,dex"},
            )
            pools = payload.get("data") or []
            if isinstance(pools, list) and pools:
                tmap = self._index_included_tokens(payload.get("included"))
                candidates = [
                    c
                    for p in pools
                    if (c := self._parse_pool_candidate(p, tmap, src, preferred_mint=cleaned)) is not None
                ]
                if candidates:
                    candidates.sort(key=self._rank_score, reverse=True)
                    return candidates[0]

            # Step 2: Try as direct Solana DEX pool address
            pool_payload, pool_src = await self._fetch_json(
                f"/networks/solana/pools/{cleaned}",
                params={"include": "base_token,quote_token,dex"},
            )
            pool_data = pool_payload.get("data")
            if isinstance(pool_data, dict) and pool_data.get("attributes"):
                tmap = self._index_included_tokens(pool_payload.get("included"))
                parsed = self._parse_pool_candidate(pool_data, tmap, pool_src)
                if parsed is not None:
                    return parsed

        # If known symbol mapped to canonical mint, fetch its exact mint pools + check for lookalike spoofs
        if target_mint is not None:
            payload, src = await self._fetch_json(
                f"/networks/solana/tokens/{target_mint}/pools",
                params={"include": "base_token,quote_token,dex"},
            )
            pools = payload.get("data") or []
            if isinstance(pools, list) and pools:
                tmap = self._index_included_tokens(payload.get("included"))
                candidates = [
                    c
                    for p in pools
                    if (c := self._parse_pool_candidate(p, tmap, src, preferred_mint=target_mint))
                    is not None
                ]
                if candidates:
                    candidates.sort(key=self._rank_score, reverse=True)
                    best = candidates[0]
                    if canonical:
                        best.symbol = canonical["symbol"]
                    return best

        # Step 3: Free-text / long-tail symbol search on Solana
        search_payload, search_src = await self._fetch_json(
            "/search/pools",
            params={"query": cleaned, "network": "solana", "include": "base_token,quote_token,dex"},
        )
        search_pools = search_payload.get("data") or []
        if not isinstance(search_pools, list) or not search_pools:
            raise LookupError(f"No active Solana DEX liquidity pools found on CoinGecko for '{cleaned}'.")

        tmap = self._index_included_tokens(search_payload.get("included"))
        candidates = [
            c
            for p in search_pools
            if (
                c := self._parse_pool_candidate(
                    p, tmap, search_src, preferred_symbol=preferred_symbol or cleaned
                )
            )
            is not None
        ]
        if not candidates:
            raise LookupError(f"Unable to parse active USD pricing for '{cleaned}' on Solana.")

        candidates.sort(key=self._rank_score, reverse=True)
        best = candidates[0]

        # Check if unverified lookalike mints exist in search results for the same ticker
        spoof_mints = {
            c.mint_address
            for c in candidates[1:]
            if c.symbol.upper() == best.symbol.upper()
            and c.mint_address != best.mint_address
            and c.coingecko_coin_id is None
        }
        if spoof_mints and best.coingecko_coin_id:
            sample_spoof = sorted(spoof_mints)[0]
            best.spoof_warning = (
                f"Lookalike ticker alert: {len(spoof_mints)} unverified '{best.symbol}' copycat mint(s) "
                f"(e.g. {sample_spoof[:6]}...{sample_spoof[-4:]}) also trade on Solana DEXs. "
                f"Always verify exact mint {best.mint_address[:6]}...{best.mint_address[-4:]}."
            )
        return best

    async def get_token_onchain_info(self, mint_address: str) -> Dict[str, Any]:
        """Fetch CoinGecko Onchain token info (gt_score, holders distribution, honeypot flags)."""
        try:
            payload, _ = await self._fetch_json(
                f"/networks/solana/tokens/{mint_address}/info",
                ttl_sec=self._settings.info_cache_ttl_sec,
            )
            data = payload.get("data")
            if isinstance(data, dict):
                return data.get("attributes") or {}
            return {}
        except RuntimeError as exc:
            logger.warning("Token info lookup unavailable for %s: %s", mint_address, exc)
            return {}

    async def get_trending_pools(self, limit: int = 8) -> List[TrendingTokenItem]:
        """Fetch live trending long-tail Solana pools from CoinGecko Onchain."""
        payload, src = await self._fetch_json(
            "/networks/solana/trending_pools",
            params={"include": "base_token,quote_token,dex"},
            ttl_sec=180,
        )
        pools = payload.get("data") or []
        tmap = self._index_included_tokens(payload.get("included"))
        items: List[TrendingTokenItem] = []
        seen_mints: set[str] = set()

        for pool_obj in pools:
            parsed = self._parse_pool_candidate(pool_obj, tmap, src)
            if parsed is None or parsed.mint_address in seen_mints:
                continue
            seen_mints.add(parsed.mint_address)
            items.append(
                TrendingTokenItem(
                    mint_address=parsed.mint_address,
                    pool_address=parsed.market.pool_address,
                    symbol=parsed.symbol,
                    name=parsed.name,
                    image_url=parsed.image_url,
                    price_usd=parsed.market.price_usd,
                    reserve_in_usd=parsed.market.reserve_in_usd,
                    volume_24h_usd=parsed.market.volume_24h_usd,
                    price_change_h24_pct=parsed.market.price_change_h24_pct,
                    dex_id=parsed.market.dex_id,
                )
            )
            if len(items) >= limit:
                break
        return items

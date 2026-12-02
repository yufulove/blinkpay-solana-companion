"""Consumer pre-swap token safety engine: Token-2022 tax detection, swap impact math, and 0-100 grading."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.coingecko_client import CoinGeckoOnchainClient, ResolvedTokenPool
from app.config import REGULATED_ISSUER_MINTS, USDC_MINT, WRAPPED_SOL_MINT
from app.schemas import (
    AuthorityAudit,
    ImpactLevel,
    RiskFactorItem,
    SafetyGrade,
    SafetyVerdict,
    SwapImpactTier,
    TokenExtensionInfo,
    TokenSafetyCheckResponse,
    TrafficLight,
)
from app.solana_rpc import MintAccountInspection, SolanaRPCClient

RETAIL_SWAP_SIZES_USD: Tuple[float, float, float] = (50.0, 250.0, 1000.0)


def compute_swap_impacts(
    price_usd: float,
    reserve_in_usd: float,
    dex_fee_pct: float = 0.25,
    transfer_fee_bps: int = 0,
    trade_sizes_usd: Tuple[float, ...] = RETAIL_SWAP_SIZES_USD,
) -> List[SwapImpactTier]:
    """
    Compute retail swap execution previews ($50, $250, $1,000) using constant-product
    single-sided pool reserve depth, DEX LP fee, and Token-2022 transfer fee basis points.
    """
    one_side_liquidity = max(reserve_in_usd / 2.0, 1.0)
    token_tax_pct = max(0.0, transfer_fee_bps / 100.0)
    tiers: List[SwapImpactTier] = []

    for trade_usd in trade_sizes_usd:
        if reserve_in_usd <= 1.0:
            impact_pct = 99.9
        else:
            impact_pct = (trade_usd / (one_side_liquidity + trade_usd)) * 100.0

        after_dex_fee = trade_usd * max(0.0, 1.0 - (dex_fee_pct / 100.0))
        after_impact = after_dex_fee * max(0.0, 1.0 - (impact_pct / 100.0))
        effective_usd = after_impact * max(0.0, 1.0 - (token_tax_pct / 100.0))

        total_cost_pct = min(100.0, max(0.0, ((trade_usd - effective_usd) / trade_usd) * 100.0))
        tokens_out = (effective_usd / price_usd) if price_usd > 0 else 0.0

        if total_cost_pct >= 5.0:
            warn: ImpactLevel = "HIGH"
        elif total_cost_pct >= 1.5:
            warn = "MODERATE"
        else:
            warn = "LOW"

        tiers.append(
            SwapImpactTier(
                trade_usd=round(trade_usd, 2),
                price_impact_pct=round(impact_pct, 3),
                dex_fee_pct=round(dex_fee_pct, 3),
                token_tax_pct=round(token_tax_pct, 3),
                total_cost_pct=round(total_cost_pct, 3),
                effective_usd_received=round(effective_usd, 2),
                estimated_tokens_received=round(tokens_out, 6),
                warning_level=warn,
            )
        )
    return tiers


def grade_from_score(score: int) -> Tuple[SafetyGrade, TrafficLight, SafetyVerdict]:
    """Map 0-100 consumer safety score to letter grade and traffic light."""
    if score >= 90:
        return "A+", "GREEN", "SAFE"
    if score >= 80:
        return "A", "GREEN", "SAFE"
    if score >= 72:
        return "B", "GREEN", "SAFE"
    if score >= 60:
        return "C", "AMBER", "CAUTION"
    if score >= 45:
        return "D", "AMBER", "CAUTION"
    return "F", "RED", "DANGER"


def evaluate_safety_factors(
    mint_address: str,
    symbol: str,
    coingecko_coin_id: Optional[str],
    reserve_in_usd: float,
    volume_24h_usd: float,
    mint_authority_active: bool,
    freeze_authority_active: bool,
    top_5_whale_pct: float,
    top_10_whale_pct: float,
    extensions: TokenExtensionInfo,
    is_honeypot: bool = False,
) -> Tuple[int, SafetyGrade, TrafficLight, SafetyVerdict, List[RiskFactorItem], List[str]]:
    """Deterministic, transparent 0-100 consumer safety scoring engine."""
    score = 100
    factors: List[RiskFactorItem] = []
    bullets: List[str] = []

    is_regulated = mint_address in REGULATED_ISSUER_MINTS
    is_wsol = mint_address == WRAPPED_SOL_MINT

    # 1. Honeypot check
    if is_honeypot:
        score -= 65
        factors.append(
            RiskFactorItem(
                label="Honeypot Detection",
                delta_points=-65,
                status="FAIL",
                detail="CoinGecko Onchain intelligence flagged transfer/sell restrictions.",
            )
        )
        bullets.append("🚨 HONEYPOT WARNING: Onchain intelligence flags sell restrictions on this token.")

    # 2. Mint authority check
    if mint_authority_active and not is_wsol:
        if is_regulated:
            score -= 8
            factors.append(
                RiskFactorItem(
                    label="Mint Authority",
                    delta_points=-8,
                    status="WARN",
                    detail="Regulated issuer retains supply minting authority (standard for fiat-backed stablecoins).",
                )
            )
            bullets.append(
                f"ℹ️ Regulated Issuer Supply: {symbol} issuer can mint/redeem tokens against fiat reserves."
            )
        else:
            score -= 32
            factors.append(
                RiskFactorItem(
                    label="Mint Authority",
                    delta_points=-32,
                    status="FAIL",
                    detail="Active mintAuthority: creator can print unlimited new tokens and dilute holders.",
                )
            )
            bullets.append(
                "⚠️ Supply Dilution Risk: Creator still holds Mint Authority and can print infinite tokens."
            )
    else:
        factors.append(
            RiskFactorItem(
                label="Mint Authority",
                delta_points=0,
                status="PASS",
                detail="Mint authority is permanently revoked (fixed maximum supply).",
            )
        )
        bullets.append("✅ Fixed Supply: Creator cannot print extra tokens (Mint Authority revoked).")

    # 3. Freeze authority check
    if freeze_authority_active and not is_wsol:
        if is_regulated:
            score -= 8
            factors.append(
                RiskFactorItem(
                    label="Freeze Authority",
                    delta_points=-8,
                    status="WARN",
                    detail="Regulated compliance freeze authority is active (standard for USDC/USDT/PYUSD).",
                )
            )
            bullets.append(
                f"ℹ️ Compliance Controls: Regulated {symbol} issuer retains legal freeze capability."
            )
        else:
            score -= 30
            factors.append(
                RiskFactorItem(
                    label="Freeze Authority",
                    delta_points=-30,
                    status="FAIL",
                    detail="Active freezeAuthority: creator can freeze your token account and block selling.",
                )
            )
            bullets.append(
                "🚨 Wallet Freeze Risk: Creator can freeze your wallet balance and prevent you from selling!"
            )
    else:
        factors.append(
            RiskFactorItem(
                label="Freeze Authority",
                delta_points=0,
                status="PASS",
                detail="Freeze authority is permanently revoked — nobody can freeze your tokens.",
            )
        )
        bullets.append("✅ Unfreezable Balance: Freeze Authority is revoked — your wallet cannot be locked.")

    # 4. Token-2022 Extensions & Transfer Fee check
    if extensions.has_transfer_fee:
        fee_pct = extensions.transfer_fee_pct
        if extensions.transfer_fee_bps > 1000:
            deduction = -42
            status = "FAIL"
        elif extensions.transfer_fee_bps > 300:
            deduction = -22
            status = "WARN"
        else:
            deduction = -12
            status = "WARN"
        score += deduction
        factors.append(
            RiskFactorItem(
                label="Token-2022 Transfer Tax",
                delta_points=deduction,
                status=status,
                detail=f"Token-2022 transferFeeConfig deducts {fee_pct:.2f}% ({extensions.transfer_fee_bps} bps) on every transfer/swap.",
            )
        )
        bullets.append(
            f"💸 Built-in Token-2022 Tax: Every swap or wallet transfer automatically deducts {fee_pct:.2f}% ({extensions.transfer_fee_bps} bps)."
        )
    else:
        factors.append(
            RiskFactorItem(
                label="Transfer Tax Check",
                delta_points=0,
                status="PASS",
                detail="0.00% protocol transfer tax (no Token-2022 transferFeeConfig deduction).",
            )
        )

    if extensions.non_transferable:
        score -= 50
        factors.append(
            RiskFactorItem(
                label="Non-Transferable Extension",
                delta_points=-50,
                status="FAIL",
                detail="Soulbound Token-2022 asset: tokens cannot be transferred or sold after purchase.",
            )
        )
        bullets.append("🚨 Soulbound Token: NonTransferable extension prevents selling or sending!")

    if extensions.permanent_delegate and not is_regulated:
        score -= 38
        factors.append(
            RiskFactorItem(
                label="Permanent Delegate",
                delta_points=-38,
                status="FAIL",
                detail="Unverified Token-2022 permanentDelegate can seize or burn tokens from any wallet.",
            )
        )
        bullets.append("🚨 Permanent Delegate Active: Delegate address has authority over holder balances.")

    # 5. Pool Liquidity & Phantom Liquidity Trap check
    is_phantom_tvl = (
        reserve_in_usd > 500_000.0
        and volume_24h_usd < (reserve_in_usd * 0.0005)
        and coingecko_coin_id is None
    )
    if is_phantom_tvl:
        score -= 48
        factors.append(
            RiskFactorItem(
                label="Phantom Liquidity Trap",
                delta_points=-48,
                status="FAIL",
                detail=f"Unverified pool reports ${reserve_in_usd:,.0f} reserve with only ${volume_24h_usd:,.0f} 24h volume (single-sided/spoofed TVL).",
            )
        )
        bullets.append(
            f"🚨 Spoofed Liquidity Alert: Pool claims ${reserve_in_usd:,.0f} TVL with near-zero real trading volume (${volume_24h_usd:,.0f})."
        )
    elif reserve_in_usd < 5_000.0:
        score -= 40
        factors.append(
            RiskFactorItem(
                label="DEX Liquidity Depth",
                delta_points=-40,
                status="FAIL",
                detail=f"Micro liquidity (${reserve_in_usd:,.0f} reserve): severe slippage even on small retail swaps.",
            )
        )
        bullets.append(
            f"🚨 Thin Pool Liquidity (${reserve_in_usd:,.0f}): High price impact even on $250 swaps."
        )
    elif reserve_in_usd < 25_000.0:
        score -= 22
        factors.append(
            RiskFactorItem(
                label="DEX Liquidity Depth",
                delta_points=-22,
                status="WARN",
                detail=f"Shallow liquidity (${reserve_in_usd:,.0f} reserve): keep swap sizes small.",
            )
        )
        bullets.append(
            f"⚠️ Shallow Pool Depth (${reserve_in_usd:,.0f}): Consider splitting swaps above $250."
        )
    elif reserve_in_usd < 100_000.0:
        score -= 10
        factors.append(
            RiskFactorItem(
                label="DEX Liquidity Depth",
                delta_points=-10,
                status="WARN",
                detail=f"Moderate liquidity (${reserve_in_usd:,.0f} reserve): suitable for retail swaps under $1,000.",
            )
        )
        bullets.append(f"💧 Moderate Pool Depth (${reserve_in_usd:,.0f}): Smooth for $50–$250 swaps.")
    else:
        factors.append(
            RiskFactorItem(
                label="DEX Liquidity Depth",
                delta_points=0,
                status="PASS",
                detail=f"Deep on-chain liquidity (${reserve_in_usd:,.0f} reserve) verified via CoinGecko Onchain.",
            )
        )
        bullets.append(
            f"💧 Healthy Pool Liquidity: ${reserve_in_usd:,.0f} reserve supports everyday consumer swaps with minimal slippage."
        )

    # 6. Whale Concentration check
    if not is_wsol and not is_regulated:
        if top_5_whale_pct >= 60.0 or top_10_whale_pct >= 78.0:
            score -= 18
            factors.append(
                RiskFactorItem(
                    label="Whale Concentration",
                    delta_points=-18,
                    status="FAIL",
                    detail=f"High concentration: Top 5 wallets hold ~{top_5_whale_pct:.1f}% (Top 10: {top_10_whale_pct:.1f}%).",
                )
            )
            bullets.append(
                f"🐋 Heavy Whale Concentration: Top 5 wallets control ~{top_5_whale_pct:.1f}% of token supply."
            )
        elif top_5_whale_pct >= 35.0 or top_10_whale_pct >= 52.0:
            score -= 8
            factors.append(
                RiskFactorItem(
                    label="Whale Concentration",
                    delta_points=-8,
                    status="WARN",
                    detail=f"Moderate concentration: Top 5 wallets hold ~{top_5_whale_pct:.1f}% (Top 10: {top_10_whale_pct:.1f}%).",
                )
            )
        else:
            factors.append(
                RiskFactorItem(
                    label="Whale Concentration",
                    delta_points=0,
                    status="PASS",
                    detail=f"Well-distributed supply: Top 5 wallets hold ~{top_5_whale_pct:.1f}%.",
                )
            )

    # 7. CoinGecko Verification Status
    if coingecko_coin_id is None and not is_wsol:
        score -= 8
        factors.append(
            RiskFactorItem(
                label="CoinGecko Catalog Listing",
                delta_points=-8,
                status="WARN",
                detail="Unverified long-tail DEX token (not yet listed on main CoinGecko catalog).",
            )
        )
        bullets.append(
            "🔎 Unlisted Long-Tail Token: Not yet verified on CoinGecko's main catalog — double-check mint address."
        )
    else:
        factors.append(
            RiskFactorItem(
                label="CoinGecko Catalog Listing",
                delta_points=0,
                status="PASS",
                detail=f"Verified CoinGecko asset ({coingecko_coin_id or 'solana'}).",
            )
        )

    final_score = max(0, min(100, score))
    grade, light, verdict = grade_from_score(final_score)
    return final_score, grade, light, verdict, factors, bullets


def format_telegram_alert_card(
    symbol: str,
    name: str,
    mint_address: str,
    score: int,
    grade: SafetyGrade,
    traffic_light: TrafficLight,
    verdict: SafetyVerdict,
    price_usd: float,
    reserve_usd: float,
    program_type: str,
    transfer_fee_pct: float,
    mint_auth: bool,
    freeze_auth: bool,
    swap_250: SwapImpactTier,
    blink_url: str,
) -> str:
    """Format a ready-to-paste Telegram / X pre-swap safety bot alert card."""
    icon = {"GREEN": "🟢", "AMBER": "🟡", "RED": "🔴"}[traffic_light]
    price_str = f"${price_usd:,.6f}" if price_usd < 1.0 else f"${price_usd:,.2f}"
    tax_str = f"{transfer_fee_pct:.2f}% Tax ⚠️" if transfer_fee_pct > 0 else "0% Tax ✅"
    mint_str = "Active ⚠️" if mint_auth else "Revoked ✅"
    freeze_str = "Active 🚨" if freeze_auth else "Revoked ✅"

    return (
        f"{icon} BlinkPay Pre-Swap Check: ${symbol} ({name})\n"
        f"Verdict: {verdict} • Score {score}/100 (Grade {grade})\n"
        f"• Mint: {mint_address[:6]}...{mint_address[-6:]} ({program_type})\n"
        f"• Live Price: {price_str} | Pool Depth: ${reserve_usd:,.0f}\n"
        f"• Authorities: Mint {mint_str} | Freeze {freeze_str} | {tax_str}\n"
        f"• $250 Swap Preview: Receive ~${swap_250.effective_usd_received:,.2f} value "
        f"({swap_250.total_cost_pct:.2f}% total impact+fees)\n"
        f"⚡ Verify via Solana Blink: {blink_url}\n"
        f"📊 Powered by CoinGecko Onchain API"
    )


class SafetyCheckService:
    """Orchestrates CoinGecko Onchain + Solana Mainnet RPC for 1-tap consumer pre-swap checks."""

    def __init__(self, cg_client: CoinGeckoOnchainClient, rpc_client: SolanaRPCClient) -> None:
        self._cg = cg_client
        self._rpc = rpc_client

    async def check_token(self, query: str, base_url: str = "http://127.0.0.1:8093") -> TokenSafetyCheckResponse:
        resolved: ResolvedTokenPool = await self._cg.resolve_token_and_pool(query)
        mint = resolved.mint_address

        mint_inspection_task = self._rpc.inspect_mint_account(mint)
        cg_info_task = self._cg.get_token_onchain_info(mint)
        mint_info, cg_info = await asyncio.gather(mint_inspection_task, cg_info_task)

        # Whale concentration: try Solana RPC getTokenLargestAccounts first, then CoinGecko Onchain holders fallback
        rpc_whales = await self._rpc.get_largest_accounts_concentration(
            mint, mint_info.total_supply_ui
        )
        holders_obj: Dict[str, Any] = cg_info.get("holders") or {}
        holder_count = holders_obj.get("count")
        dist_obj: Dict[str, Any] = holders_obj.get("distribution_percentage") or {}

        if rpc_whales is not None:
            top_5_pct, top_10_pct = rpc_whales
            conc_source = "solana_rpc:getTokenLargestAccounts"
        elif dist_obj.get("top_10") is not None:
            try:
                top_10_pct = round(float(dist_obj["top_10"]), 2)
            except (TypeError, ValueError):
                top_10_pct = 0.0
            # Top 5 share conservatively estimated from Top 10 distribution when RPC blocks mega-mint scan
            top_5_pct = round(min(top_10_pct, top_10_pct * 0.68), 2)
            conc_source = "coingecko_onchain:holders_distribution"
        else:
            top_5_pct, top_10_pct = 0.0, 0.0
            conc_source = "unavailable_for_wrapped_native"

        cg_coin_id = resolved.coingecko_coin_id or cg_info.get("coingecko_coin_id")
        image_url = resolved.image_url or cg_info.get("image_url")
        gt_score_raw = cg_info.get("gt_score")
        gt_score = round(float(gt_score_raw), 1) if gt_score_raw is not None else None
        is_honeypot = bool(cg_info.get("is_honeypot") is True)

        mint_active = mint_info.mint_authority is not None
        freeze_active = mint_info.freeze_authority is not None
        is_regulated = mint in REGULATED_ISSUER_MINTS

        if mint == WRAPPED_SOL_MINT:
            mint_plain = "No — Wrapped SOL is backed 1:1 by native SOL lamports."
            freeze_plain = "No — Native Wrapped SOL accounts cannot be frozen by a token creator."
        else:
            if mint_active:
                mint_plain = (
                    "Regulated issuer can mint against reserves."
                    if is_regulated
                    else "YES — Creator can print unlimited new tokens!"
                )
            else:
                mint_plain = "No — Mint authority is permanently revoked."

            if freeze_active:
                freeze_plain = (
                    "Regulated issuer holds compliance freeze authority."
                    if is_regulated
                    else "YES — Creator can freeze your wallet balance!"
                )
            else:
                freeze_plain = "No — Freeze authority is permanently revoked."

        authority_audit = AuthorityAudit(
            program_type=mint_info.program_type,
            program_id=mint_info.program_id,
            decimals=mint_info.decimals,
            total_supply_ui=round(mint_info.total_supply_ui, 4),
            mint_authority_active=mint_active,
            mint_authority_address=mint_info.mint_authority,
            mint_authority_plain=mint_plain,
            freeze_authority_active=freeze_active,
            freeze_authority_address=mint_info.freeze_authority,
            freeze_authority_plain=freeze_plain,
            is_regulated_issuer=is_regulated,
            top_5_whale_pct=top_5_pct,
            top_10_whale_pct=top_10_pct,
            holder_count=int(holder_count) if holder_count is not None else None,
            concentration_source=conc_source,
            token_extensions=mint_info.extensions,
        )

        swap_impacts = compute_swap_impacts(
            price_usd=resolved.market.price_usd,
            reserve_in_usd=resolved.market.reserve_in_usd,
            dex_fee_pct=resolved.market.dex_fee_pct,
            transfer_fee_bps=mint_info.extensions.transfer_fee_bps,
        )

        score, grade, light, verdict, factors, bullets = evaluate_safety_factors(
            mint_address=mint,
            symbol=resolved.symbol,
            coingecko_coin_id=cg_coin_id,
            reserve_in_usd=resolved.market.reserve_in_usd,
            volume_24h_usd=resolved.market.volume_24h_usd,
            mint_authority_active=mint_active,
            freeze_authority_active=freeze_active,
            top_5_whale_pct=top_5_pct,
            top_10_whale_pct=top_10_pct,
            extensions=mint_info.extensions,
            is_honeypot=is_honeypot,
        )

        headline_map = {
            "SAFE": f"{resolved.symbol} passed key pre-swap safety checks with deep liquidity and transparent token rules.",
            "CAUTION": f"Proceed with care: review {resolved.symbol}'s transfer fee, liquidity depth, or issuer permissions before swapping.",
            "DANGER": f"High consumer risk detected on {resolved.symbol}: severe authority, tax, or liquidity hazards found.",
        }

        input_mint = "So11111111111111111111111111111111111111112" if mint == USDC_MINT else USDC_MINT
        jupiter_url = f"https://jup.ag/swap/{input_mint}-{mint}"
        blink_url = f"{base_url.rstrip('/')}/api/actions/check/{mint}"

        telegram_card = format_telegram_alert_card(
            symbol=resolved.symbol,
            name=resolved.name,
            mint_address=mint,
            score=score,
            grade=grade,
            traffic_light=light,
            verdict=verdict,
            price_usd=resolved.market.price_usd,
            reserve_usd=resolved.market.reserve_in_usd,
            program_type=mint_info.program_type,
            transfer_fee_pct=mint_info.extensions.transfer_fee_pct,
            mint_auth=mint_active,
            freeze_auth=freeze_active,
            swap_250=swap_impacts[1],
            blink_url=blink_url,
        )

        return TokenSafetyCheckResponse(
            query=query,
            mint_address=mint,
            symbol=resolved.symbol,
            name=resolved.name,
            image_url=image_url,
            coingecko_coin_id=cg_coin_id,
            gt_score=gt_score,
            safety_score=score,
            grade=grade,
            traffic_light=light,
            verdict_label=verdict,
            headline_summary=headline_map[verdict],
            plain_english_bullets=bullets,
            risk_factors=factors,
            market=resolved.market,
            authority=authority_audit,
            swap_impacts=swap_impacts,
            spoof_warning=resolved.spoof_warning,
            jupiter_swap_url=jupiter_url,
            blink_action_url=blink_url,
            telegram_alert_card=telegram_card,
            checked_at_iso=datetime.now(timezone.utc).isoformat(),
        )

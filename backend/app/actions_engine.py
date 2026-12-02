"""Solana Actions & Blinks v2.1.3 specification endpoints for Pre-Swap Check & Cross-Token Split Pay."""

from __future__ import annotations

from typing import Dict, Optional
from urllib.parse import quote

from app.config import (
    DEFAULT_DEMO_RECIPIENT,
    SOLANA_ACTION_VERSION,
    SOLANA_CAIP2_MAINNET,
)
from app.safety_engine import SafetyCheckService, compute_swap_impacts
from app.schemas import (
    ActionGetResponse,
    ActionLinks,
    ActionParameter,
    ActionParameterOption,
    ActionPostResponse,
    ActionRule,
    ActionsJsonResponse,
    LinkedAction,
    SplitBillRequest,
)
from app.solana_rpc import (
    SolanaRPCClient,
    build_unsigned_solana_tx_base64,
    is_valid_solana_pubkey,
)
from app.split_pay_engine import SplitPayService

SOLANA_ACTIONS_HEADERS: Dict[str, str] = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, PUT, OPTIONS",
    "Access-Control-Allow-Headers": (
        "Content-Type, Authorization, Content-Encoding, Accept-Encoding, "
        "X-Action-Version, X-Blockchain-Ids"
    ),
    "Access-Control-Expose-Headers": "X-Action-Version, X-Blockchain-Ids",
    "X-Action-Version": SOLANA_ACTION_VERSION,
    "X-Blockchain-Ids": SOLANA_CAIP2_MAINNET,
}


def build_actions_json() -> ActionsJsonResponse:
    """Return root /actions.json routing rules per Solana Actions specification."""
    return ActionsJsonResponse(
        rules=[
            ActionRule(pathPattern="/blink/check/*", apiPath="/api/actions/check/*"),
            ActionRule(pathPattern="/blink/pay-split*", apiPath="/api/actions/pay-split*"),
            ActionRule(pathPattern="/api/actions/**", apiPath="/api/actions/**"),
        ]
    )


def render_traffic_light_icon_svg(light: str, grade: str) -> str:
    """Render crisp fallback SVG badge icon for Solana Blinks when token has no logo URL."""
    palette = {
        "GREEN": ("#10B981", "#052E16"),
        "AMBER": ("#F59E0B", "#451A03"),
        "RED": ("#EF4444", "#450A0A"),
    }
    fg, bg = palette.get(light.upper(), ("#06B6D4", "#0F172A"))
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="400" viewBox="0 0 400 400">'
        '<rect width="400" height="400" rx="48" fill="#0D091F"/>'
        f'<circle cx="200" cy="175" r="95" fill="{bg}" stroke="{fg}" stroke-width="10"/>'
        f'<text x="200" y="198" text-anchor="middle" fill="{fg}" font-family="sans-serif" font-size="72" font-weight="bold">{grade}</text>'
        '<text x="200" y="330" text-anchor="middle" fill="#22D3EE" font-family="sans-serif" font-size="28" font-weight="bold">BlinkPay Check</text>'
        "</svg>"
    )


class SolanaActionsService:
    """Implements GET and POST Solana Actions for pre-swap safety verification and cross-token split pay."""

    def __init__(
        self,
        safety_service: SafetyCheckService,
        split_service: SplitPayService,
        rpc_client: SolanaRPCClient,
    ) -> None:
        self._safety = safety_service
        self._split = split_service
        self._rpc = rpc_client

    async def get_safety_blink(self, mint_or_pool: str, base_url: str) -> ActionGetResponse:
        report = await self._safety.check_token(mint_or_pool, base_url=base_url)
        badge_emoji = {"GREEN": "🟢", "AMBER": "🟡", "RED": "🔴"}[report.traffic_light]
        root = base_url.rstrip("/")
        icon_url = report.image_url or f"{root}/api/actions/icon/{report.traffic_light}.svg?grade={quote(report.grade)}"

        price_fmt = (
            f"${report.market.price_usd:,.6f}"
            if report.market.price_usd < 1.0
            else f"${report.market.price_usd:,.2f}"
        )
        tax_note = (
            f"{report.authority.token_extensions.transfer_fee_pct:.2f}% Token-2022 Tax"
            if report.authority.token_extensions.has_transfer_fee
            else "0% Transfer Tax"
        )
        swap_50 = report.swap_impacts[0]
        swap_250 = report.swap_impacts[1]

        description = (
            f"{report.headline_summary} | Live CoinGecko Price: {price_fmt} • "
            f"Pool Liquidity: ${report.market.reserve_in_usd:,.0f} ({report.market.dex_id}) • "
            f"{report.authority.program_type} ({tax_note}) • "
            f"$50 Swap -> ${swap_50.effective_usd_received:.2f} | "
            f"$250 Swap -> ${swap_250.effective_usd_received:.2f} ({swap_250.total_cost_pct:.2f}% cost)."
        )

        action_base = f"/api/actions/check/{report.mint_address}"
        actions = [
            LinkedAction(
                type="transaction",
                label=f"Attest $25 Swap Check ({report.grade})",
                href=f"{action_base}?amount_usd=25",
            ),
            LinkedAction(
                type="transaction",
                label=f"Attest $50 Swap Check ({report.grade})",
                href=f"{action_base}?amount_usd=50",
            ),
            LinkedAction(
                type="transaction",
                label="Simulate Custom USD Swap",
                href=f"{action_base}?amount_usd={{amount_usd}}",
                parameters=[
                    ActionParameter(
                        name="amount_usd",
                        label="Enter USD Swap Size (e.g. 100)",
                        required=True,
                        type="number",
                    )
                ],
            ),
        ]

        return ActionGetResponse(
            type="action",
            icon=icon_url,
            title=f"{badge_emoji} {report.verdict_label} ({report.safety_score}/100 • {report.grade}) — {report.name} (${report.symbol})",
            description=description,
            label=f"Verify {report.symbol} Check",
            disabled=False,
            links=ActionLinks(actions=actions),
            blinkpay_meta={
                "kind": "token_safety_check",
                "mint_address": report.mint_address,
                "symbol": report.symbol,
                "safety_score": report.safety_score,
                "grade": report.grade,
                "traffic_light": report.traffic_light,
                "verdict_label": report.verdict_label,
                "program_type": report.authority.program_type,
                "transfer_fee_bps": report.authority.token_extensions.transfer_fee_bps,
                "jupiter_swap_url": report.jupiter_swap_url,
                "swap_impacts": [tier.model_dump() for tier in report.swap_impacts],
                "plain_english_bullets": report.plain_english_bullets[:4],
            },
        )

    async def post_safety_blink(
        self,
        mint_or_pool: str,
        account: str,
        amount_usd: float,
        base_url: str,
    ) -> ActionPostResponse:
        if not is_valid_solana_pubkey(account):
            raise ValueError(f"Invalid Solana wallet account pubkey: '{account}'")

        report = await self._safety.check_token(mint_or_pool, base_url=base_url)
        custom_tier = compute_swap_impacts(
            price_usd=report.market.price_usd,
            reserve_in_usd=report.market.reserve_in_usd,
            dex_fee_pct=report.market.dex_fee_pct,
            transfer_fee_bps=report.authority.token_extensions.transfer_fee_bps,
            trade_sizes_usd=(max(1.0, amount_usd),),
        )[0]

        blockhash = await self._rpc.get_latest_blockhash()
        memo = (
            f"BlinkPayCheck|mint={report.mint_address}|sym={report.symbol}|"
            f"score={report.safety_score}|grade={report.grade}|"
            f"swap_usd={custom_tier.trade_usd:.2f}|net_usd={custom_tier.effective_usd_received:.2f}"
        )
        tx_b64 = build_unsigned_solana_tx_base64(
            payer_pubkey=account,
            recent_blockhash=blockhash,
            memo_text=memo,
        )

        return ActionPostResponse(
            type="transaction",
            transaction=tx_b64,
            message=(
                f"{report.symbol} ({report.verdict_label} {report.grade}): "
                f"${custom_tier.trade_usd:,.2f} swap yields ~{custom_tier.estimated_tokens_received:,.4f} {report.symbol} "
                f"(${custom_tier.effective_usd_received:,.2f} value, {custom_tier.total_cost_pct:.2f}% total impact+tax). "
                f"Guarded swap ready at {report.jupiter_swap_url}"
            ),
        )

    async def get_split_pay_blink(
        self,
        recipient: str,
        title: str,
        token: str,
        split_usd: float,
        base_url: str,
    ) -> ActionGetResponse:
        target_recipient = recipient if is_valid_solana_pubkey(recipient) else DEFAULT_DEMO_RECIPIENT
        clean_token = (token or "SOL").strip().upper()
        req = SplitBillRequest(
            title=title or "Group Dinner Split",
            total_bill_usd=max(1.0, split_usd),
            split_ways=1,
            recipient_wallet=target_recipient,
            accepted_tokens=[clean_token, "USDC"] if clean_token != "USDC" else ["USDC", "SOL"],
            extra_safety_buffer_bps=25,
        )
        split_res = await self._split.calculate_split(req, base_url=base_url)
        primary_quote = split_res.quotes[0]

        root = base_url.rstrip("/")
        icon_url = primary_quote.image_url or f"{root}/api/actions/icon/GREEN.svg?grade=PAY"

        # Compute $25 and $50 quick buttons using the live buffered unit rate
        unit_rate = primary_quote.exact_token_amount / max(primary_quote.target_share_usd, 0.01)
        amt_25 = round(25.0 * unit_rate, 5)
        amt_50 = round(50.0 * unit_rate, 5)

        q_base = (
            f"/api/actions/pay-split?recipient={target_recipient}"
            f"&title={quote(req.title, safe='')}"
        )
        actions = [
            LinkedAction(
                type="transaction",
                label=f"Pay $25 (~{amt_25} {primary_quote.symbol})",
                href=f"{q_base}&token={primary_quote.symbol}&amount_usd=25",
            ),
            LinkedAction(
                type="transaction",
                label=f"Pay $50 (~{amt_50} {primary_quote.symbol})",
                href=f"{q_base}&token={primary_quote.symbol}&amount_usd=50",
            ),
            LinkedAction(
                type="transaction",
                label="Pay Custom Cross-Token Share",
                href=f"{q_base}&token={{token}}&amount_usd={{amount_usd}}",
                parameters=[
                    ActionParameter(
                        name="amount_usd",
                        label=f"USD Share Amount (Suggested: ${split_usd:.2f})",
                        required=True,
                        type="number",
                    ),
                    ActionParameter(
                        name="token",
                        label="Choose Payment Token",
                        required=True,
                        type="select",
                        options=[
                            ActionParameterOption(label="SOL (Native Transfer)", value="SOL", selected=clean_token == "SOL"),
                            ActionParameterOption(label="USDC (1:1 Stablecoin)", value="USDC", selected=clean_token == "USDC"),
                            ActionParameterOption(label="JUP (Jupiter)", value="JUP", selected=clean_token == "JUP"),
                            ActionParameterOption(label="BONK (Community)", value="BONK", selected=clean_token == "BONK"),
                            ActionParameterOption(label="PAXG (Gold RWA)", value="PAXG", selected=clean_token == "PAXG"),
                        ],
                    ),
                ],
            ),
        ]

        return ActionGetResponse(
            type="action",
            icon=icon_url,
            title=f"⚡ BlinkPay Split: {req.title} (${split_usd:.2f} Share)",
            description=(
                f"Pay recipient {target_recipient[:6]}...{target_recipient[-6:]} in any top Solana token. "
                f"Live CoinGecko rate: 1 {primary_quote.symbol} = ${primary_quote.live_price_usd:,.4f} "
                f"(+{primary_quote.total_buffer_bps} bps slippage/volatility protection -> "
                f"{primary_quote.formatted_token_amount} {primary_quote.symbol} for ${split_usd:.2f})."
            ),
            label=f"Pay ${split_usd:.2f} in {primary_quote.symbol}",
            disabled=False,
            links=ActionLinks(actions=actions),
            blinkpay_meta={
                "kind": "cross_token_split_pay",
                "recipient_wallet": target_recipient,
                "title": req.title,
                "suggested_usd": split_usd,
                "primary_quote": primary_quote.model_dump(exclude={"qr_svg"}),
            },
        )

    async def post_split_pay_blink(
        self,
        account: str,
        recipient: str,
        title: str,
        token: str,
        amount_usd: float,
        base_url: str,
    ) -> ActionPostResponse:
        if not is_valid_solana_pubkey(account):
            raise ValueError(f"Invalid payer Solana wallet address: '{account}'")
        if not is_valid_solana_pubkey(recipient):
            raise ValueError(f"Invalid recipient Solana wallet address: '{recipient}'")

        req = SplitBillRequest(
            title=title or "BlinkPay Split",
            total_bill_usd=max(0.5, amount_usd),
            split_ways=1,
            recipient_wallet=recipient,
            accepted_tokens=[token or "SOL"],
            extra_safety_buffer_bps=25,
        )
        split_res = await self._split.calculate_split(req, base_url=base_url)
        quote_item = split_res.quotes[0]
        blockhash = await self._rpc.get_latest_blockhash()

        lamports = int(round(quote_item.exact_token_amount * 1_000_000_000)) if quote_item.is_native_sol else 0
        memo = (
            f"{split_res.memo_tag}|pay={quote_item.formatted_token_amount}_{quote_item.symbol}|"
            f"usd={amount_usd:.2f}|buf_bps={quote_item.total_buffer_bps}|to={recipient[:8]}"
        )
        tx_b64 = build_unsigned_solana_tx_base64(
            payer_pubkey=account,
            recent_blockhash=blockhash,
            memo_text=memo,
            recipient_pubkey=recipient if quote_item.is_native_sol else None,
            lamports=lamports,
        )

        return ActionPostResponse(
            type="transaction",
            transaction=tx_b64,
            message=(
                f"Prepared {quote_item.formatted_token_amount} {quote_item.symbol} "
                f"(${amount_usd:.2f} USD + {quote_item.total_buffer_bps} bps protection buffer) "
                f"for '{req.title}' -> {recipient[:6]}...{recipient[-4:]}"
            ),
        )

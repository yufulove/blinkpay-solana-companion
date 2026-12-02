"""Strict Pydantic v2 schemas for Pre-Swap Safety Checks, Cross-Token Split Bills, and Solana Blinks."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


TrafficLight = Literal["GREEN", "AMBER", "RED"]
SafetyVerdict = Literal["SAFE", "CAUTION", "DANGER"]
SafetyGrade = Literal["A+", "A", "B", "C", "D", "F"]
ImpactLevel = Literal["LOW", "MODERATE", "HIGH"]


class TokenExtensionInfo(BaseModel):
    """Parsed Token-2022 extension details from Solana Mainnet RPC."""

    has_transfer_fee: bool = False
    transfer_fee_bps: int = 0
    transfer_fee_pct: float = 0.0
    maximum_fee_raw: Optional[str] = None
    transfer_fee_authority: Optional[str] = None
    permanent_delegate: Optional[str] = None
    non_transferable: bool = False
    transfer_hook_program: Optional[str] = None
    default_account_frozen: bool = False
    detected_extensions: List[str] = Field(default_factory=list)


class AuthorityAudit(BaseModel):
    """Plain-English authority and whale concentration audit."""

    program_type: Literal["SPL Token", "Token-2022"]
    program_id: str
    decimals: int
    total_supply_ui: float
    mint_authority_active: bool
    mint_authority_address: Optional[str] = None
    mint_authority_plain: str
    freeze_authority_active: bool
    freeze_authority_address: Optional[str] = None
    freeze_authority_plain: str
    is_regulated_issuer: bool = False
    top_5_whale_pct: float
    top_10_whale_pct: float
    holder_count: Optional[int] = None
    concentration_source: str
    token_extensions: TokenExtensionInfo


class SwapImpactTier(BaseModel):
    """Retail swap execution preview for a specific USD input amount."""

    trade_usd: float
    price_impact_pct: float
    dex_fee_pct: float
    token_tax_pct: float
    total_cost_pct: float
    effective_usd_received: float
    estimated_tokens_received: float
    warning_level: ImpactLevel


class PoolMarketSnapshot(BaseModel):
    """Live CoinGecko Onchain DEX market snapshot for the primary Solana pool."""

    pool_address: str
    pool_name: str
    dex_id: str
    price_usd: float
    reserve_in_usd: float
    volume_24h_usd: float
    fdv_usd: Optional[float] = None
    market_cap_usd: Optional[float] = None
    price_change_h1_pct: float = 0.0
    price_change_h24_pct: float = 0.0
    buys_24h: int = 0
    sells_24h: int = 0
    dex_fee_pct: float = 0.25
    pool_created_at: Optional[str] = None
    data_source: str


class RiskFactorItem(BaseModel):
    """Individual transparent scoring factor contributing to the 0-100 consumer safety grade."""

    label: str
    delta_points: int
    status: Literal["PASS", "WARN", "FAIL"]
    detail: str


class TokenSafetyCheckResponse(BaseModel):
    """Complete 1-tap consumer pre-swap safety report."""

    query: str
    mint_address: str
    symbol: str
    name: str
    image_url: Optional[str] = None
    coingecko_coin_id: Optional[str] = None
    gt_score: Optional[float] = None
    safety_score: int = Field(..., ge=0, le=100)
    grade: SafetyGrade
    traffic_light: TrafficLight
    verdict_label: SafetyVerdict
    headline_summary: str
    plain_english_bullets: List[str]
    risk_factors: List[RiskFactorItem]
    market: PoolMarketSnapshot
    authority: AuthorityAudit
    swap_impacts: List[SwapImpactTier]
    spoof_warning: Optional[str] = None
    jupiter_swap_url: str
    blink_action_url: str
    telegram_alert_card: str
    checked_at_iso: str


class TrendingTokenItem(BaseModel):
    """Live trending long-tail Solana pool item from CoinGecko Onchain."""

    mint_address: str
    pool_address: str
    symbol: str
    name: str
    image_url: Optional[str] = None
    price_usd: float
    reserve_in_usd: float
    volume_24h_usd: float
    price_change_h24_pct: float
    dex_id: str


class SplitBillRequest(BaseModel):
    """Consumer cross-token bill split calculation request."""

    title: str = Field(
        default="Team Dinner Shibuya",
        min_length=2,
        max_length=80,
        description="Human-readable bill or merchant description",
    )
    total_bill_usd: float = Field(default=120.0, gt=0.1, le=1_000_000.0)
    split_ways: int = Field(default=3, ge=1, le=100)
    recipient_wallet: str = Field(
        default="7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU",
        min_length=32,
        max_length=44,
    )
    accepted_tokens: List[str] = Field(
        default_factory=lambda: ["USDC", "SOL", "JUP", "BONK", "PAXG"]
    )
    extra_safety_buffer_bps: int = Field(default=25, ge=0, le=1000)

    @field_validator("accepted_tokens")
    @classmethod
    def validate_tokens(cls, values: List[str]) -> List[str]:
        cleaned = [v.strip() for v in values if v and v.strip()]
        if not cleaned:
            raise ValueError("At least one accepted payment token is required.")
        return cleaned[:8]


class SplitTokenQuote(BaseModel):
    """Live CoinGecko-priced quote and Solana Pay URI for a single accepted payment token."""

    query_token: str
    symbol: str
    name: str
    mint_address: str
    is_native_sol: bool
    decimals: int
    image_url: Optional[str] = None
    program_type: Literal["Native SOL", "SPL Token", "Token-2022"]
    live_price_usd: float
    pool_reserve_usd: float
    price_change_h1_pct: float
    dex_slippage_bps: int
    volatility_buffer_bps: int
    token_2022_tax_bps: int
    extra_buffer_bps: int
    total_buffer_bps: int
    target_share_usd: float
    protected_usd_value: float
    exact_token_amount: float
    formatted_token_amount: str
    solana_pay_uri: str
    qr_svg: str
    settlement_note: str


class SplitBillResponse(BaseModel):
    """Complete cross-token bill split calculation and Solana Pay package."""

    title: str
    total_bill_usd: float
    split_ways: int
    per_person_usd: float
    recipient_wallet: str
    memo_tag: str
    quotes: List[SplitTokenQuote]
    blink_pay_action_url: str
    shareable_summary_text: str
    generated_at_iso: str


# --- Solana Actions & Blinks Specification Models (v2.1.3) ---


class ActionParameterOption(BaseModel):
    label: str
    value: str
    selected: Optional[bool] = None


class ActionParameter(BaseModel):
    name: str
    label: str
    required: bool = False
    type: Optional[str] = "text"
    options: Optional[List[ActionParameterOption]] = None


class LinkedAction(BaseModel):
    type: Literal["transaction", "post", "external-link"] = "transaction"
    label: str
    href: str
    parameters: Optional[List[ActionParameter]] = None


class ActionLinks(BaseModel):
    actions: List[LinkedAction]


class ActionGetResponse(BaseModel):
    """Solana Actions v2.1.3 compliant GET metadata response."""

    type: Literal["action"] = "action"
    icon: str
    title: str
    description: str
    label: str
    disabled: bool = False
    links: Optional[ActionLinks] = None
    blinkpay_meta: Optional[Dict[str, Any]] = None


class ActionPostRequest(BaseModel):
    """Solana Actions v2.1.3 POST request body containing user's base58 wallet pubkey."""

    account: str = Field(..., min_length=32, max_length=44)
    data: Optional[Dict[str, Any]] = None


class ActionPostResponse(BaseModel):
    """Solana Actions v2.1.3 POST response with base64 unsigned Solana transaction."""

    type: Literal["transaction"] = "transaction"
    transaction: str
    message: Optional[str] = None


class ActionRule(BaseModel):
    pathPattern: str
    apiPath: str


class ActionsJsonResponse(BaseModel):
    rules: List[ActionRule]

export type TrafficLight = 'GREEN' | 'AMBER' | 'RED';
export type SafetyVerdict = 'SAFE' | 'CAUTION' | 'DANGER';
export type SafetyGrade = 'A+' | 'A' | 'B' | 'C' | 'D' | 'F';
export type ImpactLevel = 'LOW' | 'MODERATE' | 'HIGH';

export interface QuickPickItem {
  mint: string;
  symbol: string;
  name: string;
  tag: string;
  is_native: string;
}

export interface TrendingTokenItem {
  mint_address: string;
  pool_address: string;
  symbol: string;
  name: string;
  image_url: string | null;
  price_usd: number;
  reserve_in_usd: number;
  volume_24h_usd: number;
  price_change_h24_pct: number;
  dex_id: string;
}

export interface TokenExtensionInfo {
  has_transfer_fee: boolean;
  transfer_fee_bps: number;
  transfer_fee_pct: number;
  maximum_fee_raw: string | null;
  transfer_fee_authority: string | null;
  permanent_delegate: string | null;
  non_transferable: boolean;
  transfer_hook_program: string | null;
  default_account_frozen: boolean;
  detected_extensions: string[];
}

export interface AuthorityAudit {
  program_type: 'SPL Token' | 'Token-2022';
  program_id: string;
  decimals: number;
  total_supply_ui: number;
  mint_authority_active: boolean;
  mint_authority_address: string | null;
  mint_authority_plain: string;
  freeze_authority_active: boolean;
  freeze_authority_address: string | null;
  freeze_authority_plain: string;
  is_regulated_issuer: boolean;
  top_5_whale_pct: number;
  top_10_whale_pct: number;
  holder_count: number | null;
  concentration_source: string;
  token_extensions: TokenExtensionInfo;
}

export interface SwapImpactTier {
  trade_usd: number;
  price_impact_pct: number;
  dex_fee_pct: number;
  token_tax_pct: number;
  total_cost_pct: number;
  effective_usd_received: number;
  estimated_tokens_received: number;
  warning_level: ImpactLevel;
}

export interface PoolMarketSnapshot {
  pool_address: string;
  pool_name: string;
  dex_id: string;
  price_usd: number;
  reserve_in_usd: number;
  volume_24h_usd: number;
  fdv_usd: number | null;
  market_cap_usd: number | null;
  price_change_h1_pct: number;
  price_change_h24_pct: number;
  buys_24h: number;
  sells_24h: number;
  dex_fee_pct: number;
  pool_created_at: string | null;
  data_source: string;
}

export interface RiskFactorItem {
  label: string;
  delta_points: number;
  status: 'PASS' | 'WARN' | 'FAIL';
  detail: string;
}

export interface TokenSafetyCheckResponse {
  query: string;
  mint_address: string;
  symbol: string;
  name: string;
  image_url: string | null;
  coingecko_coin_id: string | null;
  gt_score: number | null;
  safety_score: number;
  grade: SafetyGrade;
  traffic_light: TrafficLight;
  verdict_label: SafetyVerdict;
  headline_summary: string;
  plain_english_bullets: string[];
  risk_factors: RiskFactorItem[];
  market: PoolMarketSnapshot;
  authority: AuthorityAudit;
  swap_impacts: SwapImpactTier[];
  spoof_warning: string | null;
  jupiter_swap_url: string;
  blink_action_url: string;
  telegram_alert_card: string;
  checked_at_iso: string;
}

export interface SplitBillRequest {
  title: string;
  total_bill_usd: number;
  split_ways: number;
  recipient_wallet: string;
  accepted_tokens: string[];
  extra_safety_buffer_bps: number;
}

export interface SplitTokenQuote {
  query_token: string;
  symbol: string;
  name: string;
  mint_address: string;
  is_native_sol: boolean;
  decimals: number;
  image_url: string | null;
  program_type: 'Native SOL' | 'SPL Token' | 'Token-2022';
  live_price_usd: number;
  pool_reserve_usd: number;
  price_change_h1_pct: number;
  dex_slippage_bps: number;
  volatility_buffer_bps: number;
  token_2022_tax_bps: number;
  extra_buffer_bps: number;
  total_buffer_bps: number;
  target_share_usd: number;
  protected_usd_value: number;
  exact_token_amount: number;
  formatted_token_amount: string;
  solana_pay_uri: string;
  qr_svg: string;
  settlement_note: string;
}

export interface SplitBillResponse {
  title: string;
  total_bill_usd: number;
  split_ways: number;
  per_person_usd: number;
  recipient_wallet: string;
  memo_tag: string;
  quotes: SplitTokenQuote[];
  blink_pay_action_url: string;
  shareable_summary_text: string;
  generated_at_iso: string;
}

export interface ActionParameterOption {
  label: string;
  value: string;
  selected?: boolean;
}

export interface ActionParameter {
  name: string;
  label: string;
  required?: boolean;
  type?: string;
  options?: ActionParameterOption[];
}

export interface LinkedAction {
  type: 'transaction' | 'post' | 'external-link';
  label: string;
  href: string;
  parameters?: ActionParameter[];
}

export interface ActionGetResponse {
  type: 'action';
  icon: string;
  title: string;
  description: string;
  label: string;
  disabled?: boolean;
  links?: {
    actions: LinkedAction[];
  };
  blinkpay_meta?: Record<string, unknown>;
}

export interface ActionPostResponse {
  type: 'transaction';
  transaction: string;
  message?: string;
}

export interface HealthResponse {
  status: string;
  app: string;
  version: string;
  port: number;
  coingecko_mode: string;
  solana_rpc_primary: string;
  cache_entries: number;
}

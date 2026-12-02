<template>
  <section class="space-y-5" data-testid="safety-panel">
    <!-- Top Search & 1-Tap Quick-Picks Card -->
    <div class="superapp-card p-5">
      <div class="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div class="flex-1">
          <label class="block text-xs font-bold uppercase tracking-wider text-cyan-300 mb-1.5">
            1-Tap Pre-Swap Token & Pool Safety Scanner
          </label>
          <form class="flex gap-2.5" @submit.prevent="submitSearch">
            <div class="relative flex-1">
              <Search class="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
              <input
                v-model="searchInput"
                data-testid="safety-search-input"
                type="text"
                placeholder="Paste Solana token mint, DEX pool address, or ticker (e.g. BONK, BERN, PAXG, JUP)..."
                class="superapp-input w-full pl-10 pr-4"
              />
            </div>
            <button
              type="submit"
              data-testid="safety-check-btn"
              :disabled="loading"
              class="px-5 py-2.5 rounded-xl font-bold text-sm bg-gradient-to-r from-cyan-400 to-violet-500 text-slate-950 hover:brightness-110 disabled:opacity-50 transition-all flex items-center gap-2 shrink-0"
            >
              <Shield class="w-4 h-4" />
              <span>{{ loading ? 'Checking...' : 'Check Safety' }}</span>
            </button>
          </form>
        </div>

        <!-- Quick-Pick Presets -->
        <div class="lg:max-w-xl">
          <div class="text-[11px] font-semibold text-slate-400 mb-1.5">
            Instant Presets (Popular, Token-2022 Tax & Gold RWA):
          </div>
          <div class="flex flex-wrap gap-1.5">
            <button
              v-for="item in quickPicks"
              :key="item.symbol"
              type="button"
              :data-testid="`quickpick-${item.symbol}`"
              class="px-2.5 py-1.5 rounded-lg text-xs font-semibold border transition-all flex items-center gap-1.5"
              :class="
                report?.symbol === item.symbol
                  ? 'bg-cyan-400/20 border-cyan-400 text-cyan-200'
                  : 'bg-[#0B061B] border-violet-400/20 text-slate-300 hover:border-cyan-400/50'
              "
              @click="selectPreset(item.symbol)"
            >
              <span class="font-bold">{{ item.symbol }}</span>
              <span class="text-[10px] text-slate-400 hidden sm:inline">· {{ item.tag }}</span>
            </button>
          </div>
        </div>
      </div>

      <!-- Live CoinGecko Trending Long-Tail Strip -->
      <div
        v-if="trending.length > 0"
        class="mt-3.5 pt-3 border-t border-violet-400/15 flex items-center gap-2 overflow-x-auto"
      >
        <span class="text-[11px] font-bold text-fuchsia-300 shrink-0 flex items-center gap-1">
          <Flame class="w-3.5 h-3.5 text-fuchsia-400" />
          Live Long-Tail Trending:
        </span>
        <button
          v-for="t in trending"
          :key="t.mint_address"
          type="button"
          class="px-2.5 py-1 rounded-full bg-violet-950/60 hover:bg-violet-900/70 border border-violet-400/20 text-xs text-slate-200 flex items-center gap-1.5 shrink-0 transition-colors"
          @click="selectPreset(t.mint_address)"
        >
          <span class="font-semibold">{{ t.symbol }}</span>
          <span
            class="text-[10px] font-mono"
            :class="t.price_change_h24_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'"
          >
            {{ t.price_change_h24_pct >= 0 ? '+' : '' }}{{ t.price_change_h24_pct.toFixed(1) }}%
          </span>
        </button>
      </div>
    </div>

    <!-- Error Banner -->
    <div
      v-if="errorMsg"
      class="p-4 rounded-2xl bg-rose-950/70 border border-rose-500/40 text-rose-200 text-sm flex items-center gap-3"
    >
      <AlertTriangle class="w-5 h-5 text-rose-400 shrink-0" />
      <span>{{ errorMsg }}</span>
    </div>

    <!-- Loading Skeleton -->
    <div v-if="loading && !report" class="superapp-card p-10 text-center text-slate-300">
      <div class="inline-block w-8 h-8 border-2 border-cyan-400 border-t-transparent rounded-full animate-spin mb-3"></div>
      <p class="text-sm font-medium">Inspecting live CoinGecko Onchain pools & Solana Mainnet mint account...</p>
    </div>

    <!-- Main Safety Report Grid -->
    <div v-if="report" class="grid grid-cols-1 lg:grid-cols-12 gap-5" data-testid="safety-report-loaded">
      <!-- Left 5 Cols: Traffic Light Verdict + Plain-English Takeaways + Factor Audit -->
      <div class="lg:col-span-5 space-y-5">
        <!-- Traffic Light Hero Card -->
        <div class="superapp-card p-5 relative overflow-hidden">
          <div
            class="absolute inset-x-0 top-0 h-1.5"
            :class="{
              'bg-gradient-to-r from-emerald-400 to-cyan-400': report.traffic_light === 'GREEN',
              'bg-gradient-to-r from-amber-400 to-orange-400': report.traffic_light === 'AMBER',
              'bg-gradient-to-r from-rose-500 to-red-600': report.traffic_light === 'RED',
            }"
          ></div>

          <div class="flex items-start justify-between gap-4">
            <div class="flex items-center gap-3.5">
              <img
                v-if="report.image_url"
                :src="report.image_url"
                :alt="report.symbol"
                class="w-13 h-13 w-12 h-12 rounded-2xl object-cover border border-violet-400/30 bg-midnight-950"
              />
              <div
                v-else
                class="w-12 h-12 rounded-2xl bg-violet-900/60 border border-violet-400/30 flex items-center justify-center font-extrabold text-cyan-300"
              >
                {{ report.symbol.slice(0, 3) }}
              </div>
              <div>
                <div class="flex items-center gap-2 flex-wrap">
                  <h2 class="text-xl font-extrabold text-white">{{ report.name }}</h2>
                  <span class="text-sm font-mono font-bold text-cyan-300">${{ report.symbol }}</span>
                </div>
                <div class="flex items-center gap-2 mt-1 flex-wrap">
                  <span
                    class="text-[11px] font-bold px-2 py-0.5 rounded-md border"
                    :class="
                      report.authority.program_type === 'Token-2022'
                        ? 'bg-fuchsia-500/20 border-fuchsia-400/40 text-fuchsia-200'
                        : 'bg-violet-500/15 border-violet-400/30 text-violet-200'
                    "
                  >
                    {{ report.authority.program_type }}
                  </span>
                  <span class="text-[11px] font-mono text-slate-400">
                    {{ report.mint_address.slice(0, 6) }}...{{ report.mint_address.slice(-6) }}
                  </span>
                </div>
              </div>
            </div>

            <!-- 3-Lamp Consumer Traffic Light + Score Pill -->
            <div class="flex items-center gap-3 shrink-0">
              <div class="flex flex-col gap-1.5 p-2 rounded-xl bg-[#090514] border border-violet-400/20">
                <span
                  class="w-3.5 h-3.5 rounded-full transition-all"
                  :class="
                    report.traffic_light === 'RED'
                      ? 'bg-rose-500 shadow-[0_0_12px_#f43f5e]'
                      : 'bg-rose-950/50'
                  "
                ></span>
                <span
                  class="w-3.5 h-3.5 rounded-full transition-all"
                  :class="
                    report.traffic_light === 'AMBER'
                      ? 'bg-amber-400 shadow-[0_0_12px_#fbbf24]'
                      : 'bg-amber-950/50'
                  "
                ></span>
                <span
                  class="w-3.5 h-3.5 rounded-full transition-all"
                  :class="
                    report.traffic_light === 'GREEN'
                      ? 'bg-emerald-400 shadow-[0_0_12px_#34d399]'
                      : 'bg-emerald-950/50'
                  "
                ></span>
              </div>

              <div class="text-right">
                <div
                  data-testid="verdict-badge"
                  class="inline-flex items-center gap-1.5 px-3 py-1 rounded-xl text-xs font-extrabold tracking-wide border"
                  :class="verdictClasses"
                >
                  <span>{{ report.verdict_label }}</span>
                  <span>·</span>
                  <span>Grade {{ report.grade }}</span>
                </div>
                <div class="mt-1 text-2xl font-extrabold font-mono text-white">
                  {{ report.safety_score }}<span class="text-xs text-slate-400 font-normal">/100</span>
                </div>
              </div>
            </div>
          </div>

          <p class="mt-3.5 text-sm text-slate-200 leading-relaxed bg-[#0B061B]/80 p-3 rounded-xl border border-violet-400/15">
            {{ report.headline_summary }}
          </p>

          <!-- Lookalike Spoof Warning -->
          <div
            v-if="report.spoof_warning"
            class="mt-3 p-3 rounded-xl bg-amber-500/10 border border-amber-400/30 text-xs text-amber-200 flex items-start gap-2"
          >
            <AlertTriangle class="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
            <span>{{ report.spoof_warning }}</span>
          </div>

          <!-- Plain-English Consumer Takeaways -->
          <div class="mt-4">
            <h3 class="text-xs font-bold uppercase tracking-wider text-cyan-300 mb-2">
              Plain-English Pre-Swap Takeaways
            </h3>
            <ul class="space-y-2">
              <li
                v-for="(bullet, idx) in report.plain_english_bullets"
                :key="idx"
                class="text-xs text-slate-200 bg-[#0D0820] px-3 py-2 rounded-lg border border-violet-400/10 leading-relaxed"
              >
                {{ bullet }}
              </li>
            </ul>
          </div>
        </div>

        <!-- Transparent Scoring Breakdown -->
        <div class="superapp-card p-5">
          <div class="flex items-center justify-between mb-3">
            <h3 class="text-xs font-bold uppercase tracking-wider text-violet-300">
              Safety Score Audit Factors
            </h3>
            <span v-if="report.gt_score" class="text-[11px] font-mono text-cyan-300">
              CoinGecko GT Score: {{ report.gt_score }}/100
            </span>
          </div>
          <div class="space-y-2">
            <div
              v-for="f in report.risk_factors"
              :key="f.label"
              class="flex items-start justify-between gap-3 p-2.5 rounded-xl bg-[#0B061B]/90 border border-violet-400/10"
            >
              <div>
                <div class="flex items-center gap-2">
                  <span
                    class="w-2 h-2 rounded-full"
                    :class="{
                      'bg-emerald-400': f.status === 'PASS',
                      'bg-amber-400': f.status === 'WARN',
                      'bg-rose-500': f.status === 'FAIL',
                    }"
                  ></span>
                  <span class="text-xs font-bold text-white">{{ f.label }}</span>
                </div>
                <p class="text-[11px] text-slate-400 mt-0.5">{{ f.detail }}</p>
              </div>
              <span
                class="text-xs font-mono font-bold shrink-0 px-2 py-0.5 rounded-md"
                :class="
                  f.delta_points === 0
                    ? 'bg-emerald-500/15 text-emerald-300'
                    : 'bg-rose-500/15 text-rose-300'
                "
              >
                {{ f.delta_points === 0 ? 'PASS' : `${f.delta_points} pts` }}
              </span>
            </div>
          </div>
        </div>
      </div>

      <!-- Right 7 Cols: Retail Swap Impact Preview + On-Chain Authority Audit + Telegram Bot Card -->
      <div class="lg:col-span-7 space-y-5">
        <!-- Consumer Retail Swap Impact Preview ($50, $250, $1,000) -->
        <div class="superapp-card p-5">
          <div class="flex flex-wrap items-center justify-between gap-3 mb-3.5">
            <div>
              <h3 class="text-sm font-extrabold text-white flex items-center gap-2">
                <ArrowRightLeft class="w-4 h-4 text-cyan-400" />
                Consumer Pre-Swap Impact Preview ($50 / $250 / $1,000)
              </h3>
              <p class="text-xs text-slate-400">
                Computed from live CoinGecko pool depth (${{ formatCompact(report.market.reserve_in_usd) }}),
                DEX LP fee ({{ report.market.dex_fee_pct }}%), and Token-2022 transfer tax ({{
                  report.authority.token_extensions.transfer_fee_pct
                }}%)
              </p>
            </div>
            <a
              :href="report.jupiter_swap_url"
              target="_blank"
              rel="noopener noreferrer"
              class="px-3.5 py-2 rounded-xl bg-cyan-400/15 hover:bg-cyan-400/25 border border-cyan-400/40 text-xs font-bold text-cyan-200 flex items-center gap-1.5 transition-colors"
            >
              <span>Guarded Swap on Jupiter</span>
              <ExternalLink class="w-3.5 h-3.5" />
            </a>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div
              v-for="tier in report.swap_impacts"
              :key="tier.trade_usd"
              class="p-3.5 rounded-xl bg-[#0B061B] border border-violet-400/20 flex flex-col justify-between"
            >
              <div>
                <div class="flex items-center justify-between">
                  <span class="text-xs font-semibold text-slate-400">You Pay</span>
                  <span
                    class="text-[10px] font-bold px-2 py-0.5 rounded-full"
                    :class="{
                      'bg-emerald-500/15 text-emerald-300': tier.warning_level === 'LOW',
                      'bg-amber-500/15 text-amber-300': tier.warning_level === 'MODERATE',
                      'bg-rose-500/20 text-rose-300': tier.warning_level === 'HIGH',
                    }"
                  >
                    {{ tier.warning_level }} COST
                  </span>
                </div>
                <div class="text-lg font-extrabold font-mono text-white mt-0.5">
                  ${{ tier.trade_usd.toFixed(0) }} <span class="text-xs text-slate-400">USDC</span>
                </div>
              </div>

              <div class="my-3 pt-2.5 border-t border-violet-400/15">
                <div class="text-[11px] text-slate-400">Effective Value Received</div>
                <div class="text-base font-extrabold font-mono text-cyan-300">
                  ~${{ tier.effective_usd_received.toFixed(2) }}
                </div>
                <div class="text-[11px] font-mono text-slate-300 truncate">
                  ≈ {{ formatTokens(tier.estimated_tokens_received) }} {{ report.symbol }}
                </div>
              </div>

              <div class="space-y-1 text-[11px] text-slate-400 bg-[#120A2A] p-2 rounded-lg">
                <div class="flex justify-between">
                  <span>Pool Impact:</span>
                  <span class="font-mono text-slate-200">{{ tier.price_impact_pct.toFixed(2) }}%</span>
                </div>
                <div class="flex justify-between">
                  <span>DEX LP Fee:</span>
                  <span class="font-mono text-slate-200">{{ tier.dex_fee_pct.toFixed(2) }}%</span>
                </div>
                <div class="flex justify-between">
                  <span>Token-2022 Tax:</span>
                  <span
                    class="font-mono"
                    :class="tier.token_tax_pct > 0 ? 'text-amber-300 font-bold' : 'text-emerald-300'"
                  >
                    {{ tier.token_tax_pct.toFixed(2) }}%
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- On-Chain Permissions, Token-2022 Extensions & Market Stats -->
        <div class="superapp-card p-5">
          <h3 class="text-sm font-extrabold text-white mb-3.5">
            Solana Mainnet Mint Inspection & CoinGecko Pool Telemetry
          </h3>

          <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div class="p-3 rounded-xl bg-[#0B061B] border border-violet-400/15">
              <div class="text-[11px] text-slate-400">Can Creator Print Infinite Tokens?</div>
              <div
                class="text-xs font-bold mt-1"
                :class="report.authority.mint_authority_active ? 'text-amber-300' : 'text-emerald-300'"
              >
                {{ report.authority.mint_authority_plain }}
              </div>
            </div>

            <div class="p-3 rounded-xl bg-[#0B061B] border border-violet-400/15">
              <div class="text-[11px] text-slate-400">Can Creator Freeze Your Wallet?</div>
              <div
                class="text-xs font-bold mt-1"
                :class="report.authority.freeze_authority_active ? 'text-rose-300' : 'text-emerald-300'"
              >
                {{ report.authority.freeze_authority_plain }}
              </div>
            </div>

            <div class="p-3 rounded-xl bg-[#0B061B] border border-violet-400/15">
              <div class="text-[11px] text-slate-400">Token Program & Transfer Fee Extension</div>
              <div class="text-xs font-bold text-white mt-1 flex items-center gap-2 flex-wrap">
                <span>{{ report.authority.program_type }}</span>
                <span
                  v-if="report.authority.token_extensions.has_transfer_fee"
                  class="px-2 py-0.5 rounded bg-amber-500/20 text-amber-300 font-mono"
                >
                  {{ report.authority.token_extensions.transfer_fee_bps }} bps ({{
                    report.authority.token_extensions.transfer_fee_pct
                  }}%) Tax
                </span>
                <span v-else class="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 font-mono">
                  0 bps Transfer Fee
                </span>
              </div>
            </div>

            <div class="p-3 rounded-xl bg-[#0B061B] border border-violet-400/15">
              <div class="flex justify-between text-[11px] text-slate-400">
                <span>Whale Concentration (Top 5 / Top 10)</span>
                <span v-if="report.authority.holder_count" class="font-mono text-cyan-300">
                  {{ report.authority.holder_count.toLocaleString() }} holders
                </span>
              </div>
              <div class="text-xs font-bold font-mono text-white mt-1">
                Top 5: ~{{ report.authority.top_5_whale_pct.toFixed(1) }}% · Top 10:
                {{ report.authority.top_10_whale_pct.toFixed(1) }}%
              </div>
              <div class="w-full h-1.5 rounded-full bg-violet-950 mt-1.5 overflow-hidden">
                <div
                  class="h-full rounded-full bg-gradient-to-r from-cyan-400 to-fuchsia-500"
                  :style="{ width: `${Math.min(100, report.authority.top_10_whale_pct)}%` }"
                ></div>
              </div>
            </div>
          </div>

          <!-- Market Metrics Strip -->
          <div class="grid grid-cols-2 sm:grid-cols-4 gap-2.5 mt-3 pt-3 border-t border-violet-400/15 text-xs">
            <div class="bg-[#090514] p-2.5 rounded-lg">
              <div class="text-[10px] text-slate-400">Live Price (USD)</div>
              <div class="font-mono font-bold text-white mt-0.5">{{ formatUsdPrice(report.market.price_usd) }}</div>
            </div>
            <div class="bg-[#090514] p-2.5 rounded-lg">
              <div class="text-[10px] text-slate-400">Pool Liquidity</div>
              <div class="font-mono font-bold text-cyan-300 mt-0.5">
                ${{ formatCompact(report.market.reserve_in_usd) }}
              </div>
            </div>
            <div class="bg-[#090514] p-2.5 rounded-lg">
              <div class="text-[10px] text-slate-400">24h DEX Volume</div>
              <div class="font-mono font-bold text-white mt-0.5">
                ${{ formatCompact(report.market.volume_24h_usd) }}
              </div>
            </div>
            <div class="bg-[#090514] p-2.5 rounded-lg">
              <div class="text-[10px] text-slate-400">24h Buys / Sells</div>
              <div class="font-mono font-bold text-slate-200 mt-0.5">
                <span class="text-emerald-400">{{ report.market.buys_24h }}</span> /
                <span class="text-rose-400">{{ report.market.sells_24h }}</span>
              </div>
            </div>
          </div>
        </div>

        <!-- Ready-to-Paste Telegram / X Bot Alert Card -->
        <div class="superapp-card p-5">
          <div class="flex flex-wrap items-center justify-between gap-2 mb-2.5">
            <div>
              <h3 class="text-xs font-bold uppercase tracking-wider text-cyan-300">
                Telegram / X Pre-Swap Safety Bot Card
              </h3>
              <p class="text-[11px] text-slate-400">
                One-click shareable alert for group chats or instant Solana Blink unfurling
              </p>
            </div>
            <div class="flex items-center gap-2">
              <button
                type="button"
                class="px-3 py-1.5 rounded-lg bg-violet-500/20 hover:bg-violet-500/30 border border-violet-400/30 text-xs font-bold text-violet-200 flex items-center gap-1.5 transition-colors"
                @click="$emit('open-blink', report.mint_address)"
              >
                <Zap class="w-3.5 h-3.5 text-cyan-300" />
                <span>Preview Solana Blink</span>
              </button>
              <button
                type="button"
                class="px-3 py-1.5 rounded-lg bg-cyan-400 text-slate-950 hover:brightness-110 text-xs font-bold flex items-center gap-1.5 transition-all"
                @click="copyAlertCard"
              >
                <Copy class="w-3.5 h-3.5" />
                <span>{{ copied ? 'Copied!' : 'Copy Bot Alert' }}</span>
              </button>
            </div>
          </div>
          <pre
            class="p-3.5 rounded-xl bg-[#080412] border border-violet-400/20 text-xs font-mono text-slate-200 whitespace-pre-wrap leading-relaxed"
          >{{ report.telegram_alert_card }}</pre>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import {
  AlertTriangle,
  ArrowRightLeft,
  Copy,
  ExternalLink,
  Flame,
  Search,
  Shield,
  Zap,
} from 'lucide-vue-next';
import { fetchTokenSafetyCheck } from '../api/client';
import type {
  QuickPickItem,
  TokenSafetyCheckResponse,
  TrendingTokenItem,
} from '../types/api';

const props = defineProps<{
  quickPicks: QuickPickItem[];
  trending: TrendingTokenItem[];
}>();

defineEmits<{
  (e: 'open-blink', mintAddress: string): void;
}>();

const searchInput = ref('BERN');
const loading = ref(false);
const errorMsg = ref<string | null>(null);
const report = ref<TokenSafetyCheckResponse | null>(null);
const copied = ref(false);

const verdictClasses = computed(() => {
  if (!report.value) return '';
  if (report.value.traffic_light === 'GREEN') {
    return 'bg-emerald-500/15 border-emerald-400/40 text-emerald-300';
  }
  if (report.value.traffic_light === 'AMBER') {
    return 'bg-amber-500/15 border-amber-400/40 text-amber-300';
  }
  return 'bg-rose-500/20 border-rose-500/50 text-rose-300';
});

async function runCheck(targetQuery: string): Promise<void> {
  const q = targetQuery.trim();
  if (!q) return;
  loading.value = true;
  errorMsg.value = null;
  try {
    report.value = await fetchTokenSafetyCheck(q);
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'Safety check failed.';
  } finally {
    loading.value = false;
  }
}

function submitSearch(): void {
  void runCheck(searchInput.value);
}

function selectPreset(queryVal: string): void {
  searchInput.value = queryVal;
  void runCheck(queryVal);
}

async function copyAlertCard(): Promise<void> {
  if (!report.value) return;
  await navigator.clipboard.writeText(report.value.telegram_alert_card);
  copied.value = true;
  setTimeout(() => {
    copied.value = false;
  }, 1800);
}

function formatCompact(val: number): string {
  if (val >= 1_000_000_000) return `${(val / 1_000_000_000).toFixed(2)}B`;
  if (val >= 1_000_000) return `${(val / 1_000_000).toFixed(2)}M`;
  if (val >= 1_000) return `${(val / 1_000).toFixed(1)}K`;
  return val.toFixed(2);
}

function formatUsdPrice(val: number): string {
  if (val >= 1) return `$${val.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 4 })}`;
  if (val >= 0.001) return `$${val.toFixed(5)}`;
  return `$${val.toFixed(7)}`;
}

function formatTokens(val: number): string {
  if (val >= 1_000_000) return `${(val / 1_000_000).toFixed(2)}M`;
  if (val >= 1_000) return val.toLocaleString(undefined, { maximumFractionDigits: 1 });
  if (val >= 1) return val.toFixed(3);
  return val.toFixed(5);
}

onMounted(() => {
  void runCheck(props.quickPicks[1]?.symbol || 'BERN');
});
</script>

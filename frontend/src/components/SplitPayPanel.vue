<template>
  <section class="space-y-5" data-testid="split-panel">
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-5">
      <!-- Left 5 Cols: Consumer Bill Split Builder -->
      <div class="lg:col-span-5 space-y-5">
        <div class="superapp-card p-5 space-y-4">
          <div class="flex items-center justify-between">
            <div>
              <span class="text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                Cross-Token Merchant & Group Bill Split
              </span>
              <h2 class="text-lg font-extrabold text-white mt-0.5">
                Pay Any USD Share in Any Solana Token
              </h2>
            </div>
            <Receipt class="w-5 h-5 text-violet-300" />
          </div>

          <!-- 1-Tap Consumer Scenario Templates -->
          <div>
            <div class="text-[11px] font-semibold text-slate-400 mb-1.5">Quick Scenarios:</div>
            <div class="flex flex-wrap gap-1.5">
              <button
                v-for="preset in scenarioPresets"
                :key="preset.title"
                type="button"
                class="px-2.5 py-1 rounded-lg bg-[#0B061B] hover:border-cyan-400/50 border border-violet-400/20 text-xs text-slate-200 transition-colors"
                @click="applyScenario(preset)"
              >
                {{ preset.label }}
              </button>
            </div>
          </div>

          <form class="space-y-3.5" @submit.prevent="runSplitCalculation">
            <div>
              <label class="block text-xs font-semibold text-slate-300 mb-1">
                Bill / Merchant Title
              </label>
              <input
                v-model="form.title"
                type="text"
                required
                class="superapp-input w-full"
                placeholder="e.g. Team Dinner Shibuya"
              />
            </div>

            <div class="grid grid-cols-2 gap-3">
              <div>
                <label class="block text-xs font-semibold text-slate-300 mb-1">
                  Total Bill (USD)
                </label>
                <input
                  v-model.number="form.total_bill_usd"
                  type="number"
                  step="0.01"
                  min="1"
                  required
                  class="superapp-input w-full font-mono"
                />
              </div>
              <div>
                <label class="block text-xs font-semibold text-slate-300 mb-1">
                  Split Ways (People)
                </label>
                <input
                  v-model.number="form.split_ways"
                  type="number"
                  min="1"
                  max="100"
                  required
                  class="superapp-input w-full font-mono"
                />
              </div>
            </div>

            <!-- Live Per-Person Target Banner -->
            <div
              class="p-3 rounded-xl bg-gradient-to-r from-violet-950/90 to-cyan-950/60 border border-cyan-400/25 flex items-center justify-between"
            >
              <span class="text-xs text-slate-300">Target Net Receipt / Person:</span>
              <span class="text-lg font-extrabold font-mono text-cyan-300">
                ${{ previewPerPersonUsd.toFixed(2) }} USDC eq.
              </span>
            </div>

            <div>
              <label class="block text-xs font-semibold text-slate-300 mb-1">
                Organizer Solana Wallet Address
              </label>
              <input
                v-model="form.recipient_wallet"
                type="text"
                required
                class="superapp-input w-full font-mono text-xs"
              />
            </div>

            <!-- Accepted SPL / RWA Tokens Multi-Select -->
            <div>
              <label class="block text-xs font-semibold text-slate-300 mb-1.5">
                Accepted Payment Tokens (Live CoinGecko Priced)
              </label>
              <div class="flex flex-wrap gap-1.5 mb-2">
                <button
                  v-for="sym in tokenOptions"
                  :key="sym"
                  type="button"
                  class="px-2.5 py-1.5 rounded-lg text-xs font-bold border transition-all"
                  :class="
                    form.accepted_tokens.includes(sym)
                      ? 'bg-cyan-400/20 border-cyan-400 text-cyan-200'
                      : 'bg-[#0B061B] border-violet-400/20 text-slate-400'
                  "
                  @click="toggleToken(sym)"
                >
                  {{ form.accepted_tokens.includes(sym) ? '✓ ' : '+ ' }}{{ sym }}
                </button>
              </div>
              <div class="flex gap-2">
                <input
                  v-model="customTokenInput"
                  type="text"
                  placeholder="Add custom SPL mint or ticker..."
                  class="superapp-input flex-1 text-xs py-2"
                />
                <button
                  type="button"
                  class="px-3 py-2 rounded-xl bg-violet-500/20 border border-violet-400/30 text-xs font-bold text-violet-200 hover:bg-violet-500/30"
                  @click="addCustomToken"
                >
                  Add Token
                </button>
              </div>
            </div>

            <!-- Configurable Extra Slippage / Volatility Safety Margin -->
            <div>
              <div class="flex justify-between text-xs mb-1">
                <span class="text-slate-300 font-semibold">Extra Settlement Margin</span>
                <span class="font-mono text-cyan-300">+{{ form.extra_safety_buffer_bps }} bps</span>
              </div>
              <input
                v-model.number="form.extra_safety_buffer_bps"
                type="range"
                min="0"
                max="150"
                step="5"
                class="w-full accent-cyan-400 cursor-pointer"
              />
              <p class="text-[11px] text-slate-400 mt-0.5">
                Added atop automatic CoinGecko DEX liquidity impact, 1h volatility, and Token-2022 tax buffers.
              </p>
            </div>

            <button
              type="submit"
              data-testid="calculate-split-btn"
              :disabled="loading"
              class="w-full py-3 rounded-xl font-extrabold text-sm bg-gradient-to-r from-cyan-400 via-teal-300 to-violet-400 text-slate-950 hover:brightness-110 disabled:opacity-50 transition-all shadow-lg"
            >
              {{ loading ? 'Pricing Live Pools on CoinGecko...' : 'Generate Solana Pay Quotes & QR' }}
            </button>
          </form>
        </div>
      </div>

      <!-- Right 7 Cols: Multi-Token Quotes + Scan-to-Pay QR Code Studio -->
      <div class="lg:col-span-7 space-y-5">
        <div
          v-if="errorMsg"
          class="p-4 rounded-2xl bg-rose-950/70 border border-rose-500/40 text-rose-200 text-sm"
        >
          {{ errorMsg }}
        </div>

        <div
          v-if="splitResult && selectedQuote"
          class="space-y-5"
          data-testid="split-result-loaded"
        >
          <!-- Cross-Token Quote Selector Grid -->
          <div class="superapp-card p-5">
            <div class="flex flex-wrap items-center justify-between gap-2 mb-3.5">
              <div>
                <h3 class="text-sm font-extrabold text-white">
                  {{ splitResult.title }} — ${{ splitResult.per_person_usd.toFixed(2) }} / Person
                </h3>
                <p class="text-xs text-slate-400">
                  Select any accepted token below to inspect its volatility buffer & Solana Pay QR code
                </p>
              </div>
              <button
                type="button"
                class="px-3 py-1.5 rounded-xl bg-violet-500/20 hover:bg-violet-500/30 border border-violet-400/30 text-xs font-bold text-violet-200 flex items-center gap-1.5"
                @click="
                  $emit('open-pay-blink', {
                    recipient: splitResult.recipient_wallet,
                    title: splitResult.title,
                    token: selectedQuote.symbol,
                    splitUsd: splitResult.per_person_usd,
                  })
                "
              >
                <Zap class="w-3.5 h-3.5 text-cyan-300" />
                <span>Open as Solana Blink</span>
              </button>
            </div>

            <div class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-3">
              <button
                v-for="q in splitResult.quotes"
                :key="q.symbol + q.mint_address"
                type="button"
                :data-testid="`quote-card-${q.symbol}`"
                class="text-left p-3.5 rounded-xl border transition-all"
                :class="
                  selectedSymbol === q.symbol
                    ? 'bg-cyan-400/15 border-cyan-400 shadow-[0_0_20px_rgba(34,211,238,0.18)]'
                    : 'bg-[#0B061B] border-violet-400/15 hover:border-violet-400/40'
                "
                @click="selectedSymbol = q.symbol"
              >
                <div class="flex items-center justify-between gap-2">
                  <div class="flex items-center gap-2">
                    <img
                      v-if="q.image_url"
                      :src="q.image_url"
                      :alt="q.symbol"
                      class="w-6 h-6 rounded-full object-cover"
                    />
                    <span class="font-extrabold text-sm text-white">{{ q.symbol }}</span>
                  </div>
                  <span
                    class="text-[10px] font-mono font-bold px-2 py-0.5 rounded-full"
                    :class="
                      q.total_buffer_bps === 0
                        ? 'bg-emerald-500/20 text-emerald-300'
                        : 'bg-cyan-400/15 text-cyan-200'
                    "
                  >
                    {{ q.total_buffer_bps === 0 ? '0 bps Direct' : `+${q.total_buffer_bps} bps` }}
                  </span>
                </div>

                <div class="mt-2 text-base font-extrabold font-mono text-cyan-300 truncate">
                  {{ q.formatted_token_amount }} {{ q.symbol }}
                </div>
                <div class="text-[11px] text-slate-400 mt-0.5 flex justify-between">
                  <span>1 {{ q.symbol }} = ${{ formatRate(q.live_price_usd) }}</span>
                  <span class="font-mono text-slate-300">${{ q.protected_usd_value.toFixed(2) }}</span>
                </div>
              </button>
            </div>
          </div>

          <!-- Scan-to-Pay QR Code + Solana Pay URI Inspector -->
          <div class="superapp-card p-5 grid grid-cols-1 md:grid-cols-12 gap-5 items-center">
            <div class="md:col-span-5 flex flex-col items-center">
              <div
                data-testid="solana-pay-qr"
                class="w-52 h-52 p-2.5 rounded-2xl bg-white shadow-[0_0_32px_rgba(34,211,238,0.28)] qr-svg-wrapper"
                v-html="selectedQuote.qr_svg"
              ></div>
              <span class="mt-2.5 text-[11px] font-semibold text-cyan-300 flex items-center gap-1.5">
                <QrCode class="w-3.5 h-3.5" />
                Scan with Phantom, Solflare, or Backpack
              </span>
            </div>

            <div class="md:col-span-7 space-y-3">
              <div class="flex items-center justify-between">
                <span class="text-xs font-bold uppercase tracking-wider text-violet-300">
                  Selected Settlement Quote · {{ selectedQuote.program_type }}
                </span>
                <span class="text-xs font-mono text-slate-400">Memo: {{ splitResult.memo_tag }}</span>
              </div>

              <div class="p-3 rounded-xl bg-[#090514] border border-violet-400/20">
                <div class="text-xs text-slate-400">Exact Protected Payment Amount</div>
                <div class="text-2xl font-extrabold font-mono text-white mt-0.5">
                  {{ selectedQuote.formatted_token_amount }}
                  <span class="text-cyan-400">{{ selectedQuote.symbol }}</span>
                </div>
                <p class="text-[11px] text-slate-300 mt-1.5 leading-relaxed">
                  {{ selectedQuote.settlement_note }}
                </p>
              </div>

              <!-- Buffer Breakdown Pills -->
              <div class="grid grid-cols-4 gap-2 text-center text-[11px]">
                <div class="p-2 rounded-lg bg-[#0B061B] border border-violet-400/15">
                  <div class="text-slate-400">DEX Impact</div>
                  <div class="font-mono font-bold text-white">+{{ selectedQuote.dex_slippage_bps }} bps</div>
                </div>
                <div class="p-2 rounded-lg bg-[#0B061B] border border-violet-400/15">
                  <div class="text-slate-400">1h Vol Guard</div>
                  <div class="font-mono font-bold text-white">+{{ selectedQuote.volatility_buffer_bps }} bps</div>
                </div>
                <div class="p-2 rounded-lg bg-[#0B061B] border border-violet-400/15">
                  <div class="text-slate-400">T-2022 Tax</div>
                  <div
                    class="font-mono font-bold"
                    :class="selectedQuote.token_2022_tax_bps > 0 ? 'text-amber-300' : 'text-emerald-300'"
                  >
                    +{{ selectedQuote.token_2022_tax_bps }} bps
                  </div>
                </div>
                <div class="p-2 rounded-lg bg-[#0B061B] border border-violet-400/15">
                  <div class="text-slate-400">Extra Margin</div>
                  <div class="font-mono font-bold text-cyan-300">+{{ selectedQuote.extra_buffer_bps }} bps</div>
                </div>
              </div>

              <!-- Compliant Solana Pay URI -->
              <div>
                <div class="text-[11px] font-semibold text-slate-400 mb-1">
                  Compliant Solana Pay URI (`solana:&lt;recipient&gt;?amount=...`):
                </div>
                <div
                  data-testid="solana-pay-uri"
                  class="p-2.5 rounded-xl bg-[#070410] border border-violet-400/20 font-mono text-[11px] text-cyan-200 break-all"
                >
                  {{ selectedQuote.solana_pay_uri }}
                </div>
              </div>

              <div class="flex flex-wrap gap-2 pt-1">
                <button
                  type="button"
                  class="px-3.5 py-2 rounded-xl bg-cyan-400 text-slate-950 font-bold text-xs flex items-center gap-1.5 hover:brightness-110 transition-all"
                  @click="copyPayUri"
                >
                  <Copy class="w-3.5 h-3.5" />
                  <span>{{ copiedUri ? 'Copied URI!' : 'Copy Solana Pay URI' }}</span>
                </button>
                <a
                  :href="selectedQuote.solana_pay_uri"
                  class="px-3.5 py-2 rounded-xl bg-violet-500/20 hover:bg-violet-500/30 border border-violet-400/30 text-violet-100 font-bold text-xs flex items-center gap-1.5 transition-colors"
                >
                  <ExternalLink class="w-3.5 h-3.5" />
                  <span>Launch Wallet URI</span>
                </a>
                <button
                  type="button"
                  class="px-3.5 py-2 rounded-xl bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-400/30 text-emerald-200 font-bold text-xs flex items-center gap-1.5 transition-colors"
                  @click="copySummaryText"
                >
                  <Share2 class="w-3.5 h-3.5" />
                  <span>{{ copiedSummary ? 'Copied Group Message!' : 'Copy Group Split Card' }}</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
import { Copy, ExternalLink, QrCode, Receipt, Share2, Zap } from 'lucide-vue-next';
import { postSplitBill } from '../api/client';
import type { SplitBillResponse, SplitTokenQuote } from '../types/api';

defineEmits<{
  (
    e: 'open-pay-blink',
    payload: { recipient: string; title: string; token: string; splitUsd: number }
  ): void;
}>();

interface ScenarioPreset {
  label: string;
  title: string;
  total: number;
  ways: number;
  tokens: string[];
}

const scenarioPresets: ScenarioPreset[] = [
  {
    label: '🍣 Shibuya Dinner ($120 ÷ 3)',
    title: 'Team Dinner Shibuya',
    total: 120,
    ways: 3,
    tokens: ['SOL', 'USDC', 'JUP', 'BONK', 'PAXG'],
  },
  {
    label: '🏡 Lisbon Hacker House ($480 ÷ 4)',
    title: 'Lisbon Hacker House Split',
    total: 480,
    ways: 4,
    tokens: ['USDC', 'SOL', 'PAXG', 'BERN'],
  },
  {
    label: '☕ Superteam Matcha Run ($45 ÷ 3)',
    title: 'Superteam Matcha Run',
    total: 45,
    ways: 3,
    tokens: ['SOL', 'BONK', 'USDC', 'JUP'],
  },
];

const tokenOptions = ['SOL', 'USDC', 'JUP', 'BONK', 'PAXG', 'BERN'];

const form = reactive({
  title: 'Team Dinner Shibuya',
  total_bill_usd: 120,
  split_ways: 3,
  recipient_wallet: '7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU',
  accepted_tokens: ['SOL', 'USDC', 'JUP', 'BONK', 'PAXG'] as string[],
  extra_safety_buffer_bps: 25,
});

const customTokenInput = ref('');
const loading = ref(false);
const errorMsg = ref<string | null>(null);
const splitResult = ref<SplitBillResponse | null>(null);
const selectedSymbol = ref('SOL');
const copiedUri = ref(false);
const copiedSummary = ref(false);

const previewPerPersonUsd = computed(() => {
  const ways = Math.max(1, form.split_ways || 1);
  return (form.total_bill_usd || 0) / ways;
});

const selectedQuote = computed<SplitTokenQuote | null>(() => {
  if (!splitResult.value || splitResult.value.quotes.length === 0) return null;
  return (
    splitResult.value.quotes.find((q) => q.symbol === selectedSymbol.value) ||
    splitResult.value.quotes[0]
  );
});

function toggleToken(sym: string): void {
  const idx = form.accepted_tokens.indexOf(sym);
  if (idx >= 0) {
    if (form.accepted_tokens.length > 1) {
      form.accepted_tokens.splice(idx, 1);
    }
  } else {
    form.accepted_tokens.push(sym);
  }
}

function addCustomToken(): void {
  const cleaned = customTokenInput.value.trim();
  if (!cleaned) return;
  if (!form.accepted_tokens.includes(cleaned)) {
    form.accepted_tokens.push(cleaned);
  }
  customTokenInput.value = '';
}

function applyScenario(preset: ScenarioPreset): void {
  form.title = preset.title;
  form.total_bill_usd = preset.total;
  form.split_ways = preset.ways;
  form.accepted_tokens = [...preset.tokens];
  void runSplitCalculation();
}

async function runSplitCalculation(): Promise<void> {
  loading.value = true;
  errorMsg.value = null;
  try {
    const res = await postSplitBill({
      title: form.title,
      total_bill_usd: form.total_bill_usd,
      split_ways: form.split_ways,
      recipient_wallet: form.recipient_wallet,
      accepted_tokens: form.accepted_tokens,
      extra_safety_buffer_bps: form.extra_safety_buffer_bps,
    });
    splitResult.value = res;
    if (!res.quotes.some((q) => q.symbol === selectedSymbol.value) && res.quotes[0]) {
      selectedSymbol.value = res.quotes[0].symbol;
    }
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'Failed to calculate bill split.';
  } finally {
    loading.value = false;
  }
}

async function copyPayUri(): Promise<void> {
  if (!selectedQuote.value) return;
  await navigator.clipboard.writeText(selectedQuote.value.solana_pay_uri);
  copiedUri.value = true;
  setTimeout(() => {
    copiedUri.value = false;
  }, 1800);
}

async function copySummaryText(): Promise<void> {
  if (!splitResult.value) return;
  await navigator.clipboard.writeText(splitResult.value.shareable_summary_text);
  copiedSummary.value = true;
  setTimeout(() => {
    copiedSummary.value = false;
  }, 1800);
}

function formatRate(val: number): string {
  if (val >= 1) return val.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  if (val >= 0.001) return val.toFixed(4);
  return val.toFixed(6);
}

onMounted(() => {
  void runSplitCalculation();
});
</script>

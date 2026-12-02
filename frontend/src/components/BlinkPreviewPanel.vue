<template>
  <section class="space-y-5" data-testid="blink-panel">
    <!-- Mode & Endpoint Switcher Bar -->
    <div class="superapp-card p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
      <div>
        <span class="text-[11px] font-bold uppercase tracking-wider text-cyan-300">
          Solana Actions & Blinks v2.1.3 Live Unfurl Studio
        </span>
        <h2 class="text-lg font-extrabold text-white mt-0.5">
          Interactive Wallet / X Unfurled Solana Blink Previewer
        </h2>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <button
          type="button"
          data-testid="blink-mode-check"
          class="px-3.5 py-2 rounded-xl text-xs font-bold border transition-all"
          :class="
            mode === 'check'
              ? 'bg-cyan-400/20 border-cyan-400 text-cyan-200'
              : 'bg-[#0B061B] border-violet-400/20 text-slate-300'
          "
          @click="switchMode('check')"
        >
          🛡️ Pre-Swap Safety Check Blink
        </button>
        <button
          type="button"
          data-testid="blink-mode-split"
          class="px-3.5 py-2 rounded-xl text-xs font-bold border transition-all"
          :class="
            mode === 'split'
              ? 'bg-cyan-400/20 border-cyan-400 text-cyan-200'
              : 'bg-[#0B061B] border-violet-400/20 text-slate-300'
          "
          @click="switchMode('split')"
        >
          💸 Cross-Token Bill Split Blink
        </button>

        <div v-if="mode === 'check'" class="flex items-center gap-1.5 ml-1">
          <button
            v-for="sym in ['BONK', 'BERN', 'PAXG', 'JUP']"
            :key="sym"
            type="button"
            class="px-2.5 py-1.5 rounded-lg bg-violet-950/70 hover:bg-violet-900 border border-violet-400/25 text-xs font-mono text-violet-200"
            @click="loadCheckBlink(sym)"
          >
            {{ sym }}
          </button>
        </div>
      </div>
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
      <!-- Left 6 Cols: Authentic Dialect / Wallet Unfurled Solana Blink Card -->
      <div class="lg:col-span-6">
        <div
          v-if="actionData"
          data-testid="blink-card-rendered"
          class="rounded-3xl bg-[#100A24] border-2 border-violet-400/30 shadow-[0_24px_64px_rgba(6,182,212,0.18)] overflow-hidden max-w-xl mx-auto"
        >
          <!-- Blink Header Banner -->
          <div
            class="relative h-48 bg-gradient-to-br from-[#1B103D] via-[#0F172A] to-[#082F49] flex items-center justify-center p-6 border-b border-violet-400/20"
          >
            <div class="absolute top-3.5 left-4 flex items-center gap-2 px-2.5 py-1 rounded-full bg-black/50 backdrop-blur-md border border-white/10 text-[11px] text-cyan-300 font-semibold">
              <Zap class="w-3.5 h-3.5 text-cyan-400" />
              <span>Solana Blink · Mainnet Verified</span>
            </div>
            <img
              :src="actionData.icon"
              alt="Blink Icon"
              class="w-28 h-28 rounded-3xl object-cover shadow-2xl border-2 border-cyan-400/40 bg-midnight-950"
            />
          </div>

          <!-- Blink Card Content -->
          <div class="p-6 space-y-4">
            <div class="flex items-center justify-between text-xs text-slate-400">
              <span class="font-mono flex items-center gap-1.5 text-cyan-300">
                <Globe class="w-3.5 h-3.5" />
                blinkpay-companion.solana · {{ currentEndpoint }}
              </span>
            </div>

            <h3 class="text-lg font-extrabold text-white leading-snug">
              {{ actionData.title }}
            </h3>

            <p class="text-xs text-slate-300 leading-relaxed">
              {{ actionData.description }}
            </p>

            <!-- Multi-Action Blink Buttons (Direct + Parameterized) -->
            <div v-if="actionData.links?.actions" class="space-y-3 pt-1">
              <!-- Quick One-Tap Buttons -->
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                <button
                  v-for="act in quickButtons"
                  :key="act.href"
                  type="button"
                  :disabled="txLoading"
                  class="py-2.5 px-3.5 rounded-xl font-bold text-xs bg-gradient-to-r from-violet-600 to-cyan-500 text-slate-950 hover:brightness-110 disabled:opacity-50 transition-all shadow-md"
                  @click="executeBlinkAction(act.href)"
                >
                  {{ act.label }}
                </button>
              </div>

              <!-- Parameterized Custom Action Form -->
              <div
                v-for="paramAct in parameterizedActions"
                :key="paramAct.href"
                class="p-3.5 rounded-2xl bg-[#090514] border border-violet-400/20 space-y-2.5"
              >
                <div class="text-xs font-bold text-violet-200">{{ paramAct.label }}</div>
                <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <div v-for="param in paramAct.parameters" :key="param.name">
                    <select
                      v-if="param.options && param.options.length > 0"
                      v-model="paramValues[param.name]"
                      class="superapp-input w-full text-xs py-2"
                    >
                      <option
                        v-for="opt in param.options"
                        :key="opt.value"
                        :value="opt.value"
                      >
                        {{ opt.label }}
                      </option>
                    </select>
                    <input
                      v-else
                      v-model="paramValues[param.name]"
                      :type="param.type === 'number' ? 'number' : 'text'"
                      :placeholder="param.label"
                      class="superapp-input w-full text-xs py-2 font-mono"
                    />
                  </div>
                </div>
                <button
                  type="button"
                  data-testid="simulate-blink-post-btn"
                  :disabled="txLoading"
                  class="w-full py-2.5 rounded-xl bg-cyan-400/15 hover:bg-cyan-400/25 border border-cyan-400/40 text-cyan-200 font-bold text-xs transition-colors"
                  @click="submitParameterizedAction(paramAct)"
                >
                  {{ txLoading ? 'Building Unsigned Solana Tx...' : paramAct.label }}
                </button>
              </div>
            </div>

            <!-- Simulated POST Transaction Result Box -->
            <div
              v-if="txResponse"
              data-testid="blink-tx-response"
              class="p-3.5 rounded-2xl bg-emerald-950/40 border border-emerald-400/35 space-y-2"
            >
              <div class="flex items-center justify-between">
                <span class="text-xs font-extrabold text-emerald-300 flex items-center gap-1.5">
                  <CheckCircle2 class="w-4 h-4" />
                  Unsigned Solana Mainnet Transaction Ready
                </span>
                <span class="text-[10px] font-mono text-emerald-200/80">
                  {{ txResponse.transaction.length }} chars base64
                </span>
              </div>
              <p class="text-xs text-slate-200 leading-relaxed">{{ txResponse.message }}</p>
              <div class="p-2 rounded-lg bg-black/50 font-mono text-[10px] text-cyan-300 truncate">
                tx: {{ txResponse.transaction }}
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Right 6 Cols: Solana Actions Spec Headers, Routing Rules & Raw Payload -->
      <div class="lg:col-span-6 space-y-5">
        <div class="superapp-card p-5 space-y-3.5">
          <div class="flex items-center justify-between">
            <h3 class="text-sm font-extrabold text-white">
              Verified Solana Actions Specification Headers
            </h3>
            <span class="px-2.5 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 text-[11px] font-bold">
              CORS & CAIP-2 Compliant
            </span>
          </div>

          <div class="space-y-2 font-mono text-xs">
            <div class="flex justify-between p-2.5 rounded-xl bg-[#090514] border border-violet-400/15">
              <span class="text-slate-400">X-Action-Version</span>
              <span class="text-cyan-300 font-bold">{{ actionHeaders['x-action-version'] || '2.1.3' }}</span>
            </div>
            <div class="flex justify-between p-2.5 rounded-xl bg-[#090514] border border-violet-400/15">
              <span class="text-slate-400">X-Blockchain-Ids</span>
              <span class="text-violet-300 font-bold truncate max-w-[280px]">
                {{ actionHeaders['x-blockchain-ids'] || 'solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp' }}
              </span>
            </div>
            <div class="flex justify-between p-2.5 rounded-xl bg-[#090514] border border-violet-400/15">
              <span class="text-slate-400">Access-Control-Allow-Origin</span>
              <span class="text-emerald-300 font-bold">{{ actionHeaders['access-control-allow-origin'] || '*' }}</span>
            </div>
            <div class="flex justify-between p-2.5 rounded-xl bg-[#090514] border border-violet-400/15">
              <span class="text-slate-400">Active Signer Account (POST)</span>
              <span class="text-slate-200">{{ activeSigner.slice(0, 8) }}...{{ activeSigner.slice(-6) }}</span>
            </div>
          </div>

          <div v-if="jupiterUrl" class="pt-1">
            <a
              :href="jupiterUrl"
              target="_blank"
              rel="noopener noreferrer"
              class="w-full py-2.5 px-4 rounded-xl bg-violet-500/20 hover:bg-violet-500/30 border border-violet-400/35 text-xs font-bold text-violet-100 flex items-center justify-center gap-2 transition-colors"
            >
              <span>Proceed to Guarded Jupiter Swap</span>
              <ExternalLink class="w-3.5 h-3.5 text-cyan-300" />
            </a>
          </div>
        </div>

        <div class="superapp-card p-5">
          <div class="flex items-center justify-between mb-2.5">
            <h3 class="text-xs font-bold uppercase tracking-wider text-cyan-300">
              Live ActionGetResponse JSON Payload
            </h3>
            <a
              href="/actions.json"
              target="_blank"
              class="text-xs font-mono text-violet-300 hover:underline flex items-center gap-1"
            >
              <span>/actions.json</span>
              <ExternalLink class="w-3 h-3" />
            </a>
          </div>
          <pre
            class="p-3.5 rounded-xl bg-[#070410] border border-violet-400/20 text-[11px] font-mono text-slate-300 max-h-72 overflow-auto leading-relaxed"
          >{{ formattedActionJson }}</pre>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue';
import { CheckCircle2, ExternalLink, Globe, Zap } from 'lucide-vue-next';
import { fetchSolanaActionGet, postSolanaActionTx } from '../api/client';
import type { ActionGetResponse, ActionPostResponse, LinkedAction } from '../types/api';

const props = defineProps<{
  walletAddress: string | null;
  initialCheckMint: string;
  initialSplitParams: {
    recipient: string;
    title: string;
    token: string;
    splitUsd: number;
  } | null;
}>();

const DEMO_SIGNER = '7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU';

const mode = ref<'check' | 'split'>('check');
const currentEndpoint = ref('/api/actions/check/BONK');
const actionData = ref<ActionGetResponse | null>(null);
const actionHeaders = ref<Record<string, string>>({});
const txLoading = ref(false);
const txResponse = ref<ActionPostResponse | null>(null);
const paramValues = reactive<Record<string, string>>({
  amount_usd: '100',
  token: 'SOL',
});

const activeSigner = computed(() => props.walletAddress || DEMO_SIGNER);

const quickButtons = computed<LinkedAction[]>(() => {
  const list = actionData.value?.links?.actions || [];
  return list.filter((a) => !a.parameters || a.parameters.length === 0);
});

const parameterizedActions = computed<LinkedAction[]>(() => {
  const list = actionData.value?.links?.actions || [];
  return list.filter((a) => a.parameters && a.parameters.length > 0);
});

const jupiterUrl = computed<string | null>(() => {
  const meta = actionData.value?.blinkpay_meta;
  if (meta && typeof meta.jupiter_swap_url === 'string') {
    return meta.jupiter_swap_url;
  }
  return null;
});

const formattedActionJson = computed(() => {
  if (!actionData.value) return '{}';
  return JSON.stringify(actionData.value, null, 2);
});

async function loadEndpoint(path: string): Promise<void> {
  currentEndpoint.value = path;
  txResponse.value = null;
  const res = await fetchSolanaActionGet(path);
  actionData.value = res.action;
  actionHeaders.value = res.headers;
  // Auto-run a live POST preview once on load so users immediately see the real unsigned tx flow
  const firstBtn = res.action.links?.actions?.[0];
  if (firstBtn && (!firstBtn.parameters || firstBtn.parameters.length === 0)) {
    await executeBlinkAction(firstBtn.href);
  }
}

function loadCheckBlink(mintOrSym: string): void {
  mode.value = 'check';
  void loadEndpoint(`/api/actions/check/${encodeURIComponent(mintOrSym)}`);
}

function switchMode(target: 'check' | 'split'): void {
  mode.value = target;
  if (target === 'check') {
    void loadEndpoint(`/api/actions/check/${encodeURIComponent(props.initialCheckMint || 'BONK')}`);
  } else {
    const sp = props.initialSplitParams || {
      recipient: DEMO_SIGNER,
      title: 'Team Dinner Shibuya',
      token: 'SOL',
      splitUsd: 40,
    };
    const path = `/api/actions/pay-split?recipient=${encodeURIComponent(sp.recipient)}&title=${encodeURIComponent(sp.title)}&token=${encodeURIComponent(sp.token)}&split_usd=${sp.splitUsd}`;
    void loadEndpoint(path);
  }
}

async function executeBlinkAction(href: string): Promise<void> {
  txLoading.value = true;
  try {
    txResponse.value = await postSolanaActionTx(href, activeSigner.value);
  } finally {
    txLoading.value = false;
  }
}

function submitParameterizedAction(act: LinkedAction): void {
  let resolvedHref = act.href;
  for (const param of act.parameters || []) {
    const val = paramValues[param.name] || '50';
    resolvedHref = resolvedHref.replace(`{${param.name}}`, encodeURIComponent(val));
  }
  void executeBlinkAction(resolvedHref);
}

watch(
  () => props.initialCheckMint,
  (newMint) => {
    if (newMint && mode.value === 'check') {
      void loadEndpoint(`/api/actions/check/${encodeURIComponent(newMint)}`);
    }
  }
);

watch(
  () => props.initialSplitParams,
  (newSplit) => {
    if (newSplit) {
      mode.value = 'split';
      const path = `/api/actions/pay-split?recipient=${encodeURIComponent(newSplit.recipient)}&title=${encodeURIComponent(newSplit.title)}&token=${encodeURIComponent(newSplit.token)}&split_usd=${newSplit.splitUsd}`;
      void loadEndpoint(path);
    }
  }
);

onMounted(() => {
  if (props.initialSplitParams) {
    switchMode('split');
  } else {
    void loadEndpoint(`/api/actions/check/${encodeURIComponent(props.initialCheckMint || 'BONK')}`);
  }
});
</script>

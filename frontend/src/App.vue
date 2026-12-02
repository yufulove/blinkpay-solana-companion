<template>
  <div class="min-h-screen flex flex-col">
    <AppHeader
      :health="health"
      :wallet-address="walletAddress"
      @connect-wallet="handleConnectWallet"
    />

    <main class="flex-1 max-w-7xl w-full mx-auto px-5 py-6 space-y-6">
      <!-- Consumer Super-App Navigation Tabs -->
      <div class="flex flex-wrap items-center justify-between gap-4">
        <nav
          class="inline-flex p-1.5 rounded-2xl bg-[#120B26]/95 border border-violet-400/20 shadow-lg gap-1.5 flex-wrap"
          aria-label="BlinkPay Navigation"
        >
          <button
            type="button"
            data-testid="tab-safety"
            class="px-4 py-2.5 rounded-xl text-xs sm:text-sm font-extrabold flex items-center gap-2 transition-all"
            :class="
              activeTab === 'safety'
                ? 'bg-gradient-to-r from-violet-600 to-cyan-500 text-slate-950 shadow-md'
                : 'text-slate-300 hover:text-white hover:bg-violet-900/40'
            "
            @click="activeTab = 'safety'"
          >
            <ShieldCheck class="w-4 h-4" />
            <span>1-Tap Pre-Swap Safety Check</span>
          </button>

          <button
            type="button"
            data-testid="tab-split"
            class="px-4 py-2.5 rounded-xl text-xs sm:text-sm font-extrabold flex items-center gap-2 transition-all"
            :class="
              activeTab === 'split'
                ? 'bg-gradient-to-r from-violet-600 to-cyan-500 text-slate-950 shadow-md'
                : 'text-slate-300 hover:text-white hover:bg-violet-900/40'
            "
            @click="activeTab = 'split'"
          >
            <QrCode class="w-4 h-4" />
            <span>Cross-Token Bill Split & Solana Pay</span>
          </button>

          <button
            type="button"
            data-testid="tab-blinks"
            class="px-4 py-2.5 rounded-xl text-xs sm:text-sm font-extrabold flex items-center gap-2 transition-all"
            :class="
              activeTab === 'blinks'
                ? 'bg-gradient-to-r from-violet-600 to-cyan-500 text-slate-950 shadow-md'
                : 'text-slate-300 hover:text-white hover:bg-violet-900/40'
            "
            @click="activeTab = 'blinks'"
          >
            <Zap class="w-4 h-4" />
            <span>Live Solana Blinks Previewer</span>
          </button>
        </nav>

        <div v-if="walletHint" class="text-xs text-cyan-300 bg-cyan-400/10 border border-cyan-400/25 px-3 py-1.5 rounded-xl">
          {{ walletHint }}
        </div>
      </div>

      <!-- Active View -->
      <SafetyCheckPanel
        v-if="activeTab === 'safety'"
        :quick-picks="quickPicks"
        :trending="trendingTokens"
        @open-blink="openCheckBlink"
      />

      <SplitPayPanel
        v-else-if="activeTab === 'split'"
        @open-pay-blink="openSplitPayBlink"
      />

      <BlinkPreviewPanel
        v-else
        :wallet-address="walletAddress"
        :initial-check-mint="selectedBlinkMint"
        :initial-split-params="selectedSplitBlink"
      />
    </main>

    <footer class="border-t border-violet-400/15 bg-[#0A0618]/80 py-4 px-5 mt-8">
      <div class="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-3 text-xs text-slate-400">
        <div>
          <span class="font-bold text-slate-200">BlinkPay Check</span> — Built for the CoinGecko × Superteam
          <span class="text-cyan-300 font-semibold">Long Tail: Consumer Apps</span> Track
        </div>
        <div class="flex items-center gap-4">
          <span>Market & Pool Data Powered by CoinGecko Onchain API</span>
          <span>·</span>
          <span>Solana Mainnet Token / Token-2022 JSON-RPC</span>
        </div>
      </div>
    </footer>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { QrCode, ShieldCheck, Zap } from 'lucide-vue-next';
import AppHeader from './components/AppHeader.vue';
import SafetyCheckPanel from './components/SafetyCheckPanel.vue';
import SplitPayPanel from './components/SplitPayPanel.vue';
import BlinkPreviewPanel from './components/BlinkPreviewPanel.vue';
import { fetchHealth, fetchQuickPicks, fetchTrendingTokens } from './api/client';
import type { HealthResponse, QuickPickItem, TrendingTokenItem } from './types/api';

interface SolanaProvider {
  isPhantom?: boolean;
  isSolflare?: boolean;
  connect: () => Promise<{ publicKey: { toString: () => string } }>;
}

declare global {
  interface Window {
    solana?: SolanaProvider;
  }
}

const activeTab = ref<'safety' | 'split' | 'blinks'>('safety');
const health = ref<HealthResponse | null>(null);
const quickPicks = ref<QuickPickItem[]>([]);
const trendingTokens = ref<TrendingTokenItem[]>([]);
const walletAddress = ref<string | null>(null);
const walletHint = ref<string | null>(null);

const selectedBlinkMint = ref('BONK');
const selectedSplitBlink = ref<{
  recipient: string;
  title: string;
  token: string;
  splitUsd: number;
} | null>(null);

async function handleConnectWallet(): Promise<void> {
  if (window.solana) {
    try {
      const resp = await window.solana.connect();
      walletAddress.value = resp.publicKey.toString();
      walletHint.value = null;
      return;
    } catch (err) {
      walletHint.value = err instanceof Error ? err.message : 'Wallet connection declined.';
      return;
    }
  }
  walletHint.value =
    'No Phantom/Solflare extension detected in this browser — using Solana Pay QR & Blink simulation wallet.';
  setTimeout(() => {
    walletHint.value = null;
  }, 4500);
}

function openCheckBlink(mintAddress: string): void {
  selectedSplitBlink.value = null;
  selectedBlinkMint.value = mintAddress;
  activeTab.value = 'blinks';
}

function openSplitPayBlink(payload: {
  recipient: string;
  title: string;
  token: string;
  splitUsd: number;
}): void {
  selectedSplitBlink.value = payload;
  activeTab.value = 'blinks';
}

onMounted(async () => {
  const [hRes, qpRes, trRes] = await Promise.allSettled([
    fetchHealth(),
    fetchQuickPicks(),
    fetchTrendingTokens(6),
  ]);
  if (hRes.status === 'fulfilled') health.value = hRes.value;
  if (qpRes.status === 'fulfilled') quickPicks.value = qpRes.value;
  if (trRes.status === 'fulfilled') trendingTokens.value = trRes.value;
});
</script>

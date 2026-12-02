<template>
  <header class="border-b border-violet-400/15 bg-[#0D081F]/80 backdrop-blur-xl sticky top-0 z-30">
    <div class="max-w-7xl mx-auto px-5 py-3.5 flex flex-wrap items-center justify-between gap-4">
      <!-- Brand Identity -->
      <div class="flex items-center gap-3.5">
        <div
          class="w-10 h-10 rounded-xl bg-gradient-to-br from-violet-500 via-fuchsia-500 to-cyan-400 p-[1.5px] shadow-[0_0_24px_rgba(34,211,238,0.35)]"
        >
          <div class="w-full h-full rounded-[10px] bg-[#0E0922] flex items-center justify-center">
            <Zap class="w-5 h-5 text-cyan-400" />
          </div>
        </div>
        <div>
          <div class="flex items-center gap-2">
            <h1 class="text-lg font-extrabold tracking-tight text-white">
              BlinkPay <span class="text-cyan-400">Check</span>
            </h1>
            <span
              class="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-violet-500/20 text-violet-200 border border-violet-400/30"
            >
              Consumer Companion
            </span>
          </div>
          <p class="text-xs text-slate-400">
            1-Tap Pre-Swap Safety Traffic Light • Cross-Token Bill Split • Solana Blinks
          </p>
        </div>
      </div>

      <!-- Right Controls: Powered by CoinGecko + Live Mainnet Status + Wallet -->
      <div class="flex items-center gap-3 flex-wrap">
        <a
          href="https://www.coingecko.com/en/api"
          target="_blank"
          rel="noopener noreferrer"
          class="flex items-center gap-2 px-3 py-1.5 rounded-full bg-cyan-400/10 border border-cyan-400/30 text-xs font-semibold text-cyan-200 hover:bg-cyan-400/20 transition-colors"
        >
          <span class="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span>
          <span>Powered by CoinGecko API</span>
          <ExternalLink class="w-3 h-3 text-cyan-300" />
        </a>

        <div
          v-if="health"
          class="hidden md:flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-violet-950/70 border border-violet-400/20 text-xs text-slate-300"
        >
          <ShieldCheck class="w-3.5 h-3.5 text-violet-300" />
          <span>Solana Mainnet RPC</span>
        </div>

        <button
          type="button"
          class="flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-bold transition-all shadow-sm"
          :class="
            walletAddress
              ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-400/30'
              : 'bg-gradient-to-r from-violet-600 to-cyan-500 text-slate-950 hover:brightness-110'
          "
          @click="$emit('connect-wallet')"
        >
          <Wallet class="w-3.5 h-3.5" />
          <span v-if="walletAddress">
            {{ walletAddress.slice(0, 4) }}...{{ walletAddress.slice(-4) }}
          </span>
          <span v-else>Connect Phantom / Solflare</span>
        </button>
      </div>
    </div>
  </header>
</template>

<script setup lang="ts">
import { ExternalLink, ShieldCheck, Wallet, Zap } from 'lucide-vue-next';
import type { HealthResponse } from '../types/api';

defineProps<{
  health: HealthResponse | null;
  walletAddress: string | null;
}>();

defineEmits<{
  (e: 'connect-wallet'): void;
}>();
</script>

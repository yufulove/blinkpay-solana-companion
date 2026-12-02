# ⚡ BlinkPay Check — Solana Consumer Safety, Cross-Token Split Pay & Blinks Companion

[![Track](https://img.shields.io/badge/CoinGecko_%C3%97_Superteam-Long_Tail%3A_Consumer_Apps-22D3EE?style=for-the-badge)](https://www.coingecko.com/en/api)
[![Solana](https://img.shields.io/badge/Solana-Mainnet_SPL_%26_Token--2022-9945FF?style=for-the-badge)](https://solana.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-10B981?style=for-the-badge)](./LICENSE)

> **Powered by CoinGecko API** · Built as a standalone consumer Web3 super-app companion for everyday Solana wallet users, Telegram group chats, and Solana Actions/Blinks.  
> 🎥 **2-Minute YouTube Walkthrough**: **[https://youtu.be/ZK5TjvlTjY4](https://youtu.be/ZK5TjvlTjY4)** *(1080p MP4 also in [v1.0.0 Release](https://github.com/yufulove/blinkpay-solana-companion/releases/tag/v1.0.0))*

**BlinkPay Check** solves three everyday pain points for retail Solana users before they sign a swap or split a group bill:

1. **🛡️ 1-Tap Pre-Swap Token Safety Traffic Light (`SAFE / CAUTION / DANGER`)** — Translates complex on-chain Solana mint permissions (`mintAuthority`, `freezeAuthority`, **Token-2022 `transferFeeConfig` hidden transfer taxes**, phantom liquidity traps, and whale concentration) plus live CoinGecko DEX liquidity into a plain-English `0–100` grade (`A+` to `F`), retail swap impact previews (`$50 / $250 / $1,000`), and a 1-click **Telegram / X Safety Bot Alert Card**.
2. **💸 Cross-Token Bill Split & Solana Pay QR Studio** — Lets friends or merchants split any USD bill (e.g., `$120.00 ÷ 3 = $40.00 / person`) across `SOL`, `USDC`, `JUP`, `BONK`, `PAXG` (Gold RWA), or any long-tail SPL/Token-2022 asset. Live CoinGecko pool depth and 1h volatility automatically compute a **basis-point protection buffer** so the organizer is guaranteed to net the target USD value, complete with compliant `solana:` Pay URIs and crisp vector SVG QR codes.
3. **⚡ Native Solana Actions & Blinks (`v2.1.3`)** — Exposes spec-compliant `/actions.json`, `GET/POST /api/actions/check/{mint_or_pool}`, and `GET/POST /api/actions/pay-split` endpoints with CAIP-2 Mainnet headers and real unsigned Solana wire transactions, paired with an **Interactive Live Blink Unfurl Previewer** right inside the app.

---

## 📸 Product Screenshots (Live Mainnet + CoinGecko Data)

### 1. 1-Tap Consumer Pre-Swap Token Safety Check (Token-2022 Transfer Tax Detection)
![Pre-Swap Safety Check](docs/screenshots/01_preswap_safety_check.png)

### 2. Cross-Token Bill Split Calculator & Scannable Solana Pay QR Code
![Cross-Token Split Pay](docs/screenshots/02_cross_token_split_pay.png)

### 3. Live Solana Actions & Blinks (`v2.1.3`) Interactive Unfurl Studio
![Solana Blink Preview](docs/screenshots/03_solana_blink_preview.png)

---

## 🏗️ System Architecture

```mermaid
flowchart LR
    User["Consumer Browser / Phantom / Dialect Blink"] --> UI["Vue 3 + TypeScript + Tailwind Super-App"]
    User --> ActionsAPI["Solana Actions v2.1.3 (/actions.json & /api/actions/*)"]
    UI --> FastAPI["FastAPI Consumer Backend (:8093)"]
    ActionsAPI --> FastAPI
    FastAPI --> Safety["SafetyCheckService (A+ to F Traffic Light)"]
    FastAPI --> Split["SplitPayService (Slippage/Volatility Buffer + SVG QR)"]
    Safety --> CG["CoinGecko Onchain API v3 + GeckoTerminal v2 Fallback"]
    Split --> CG
    CG --> Cache[("SQLite TTL Cache (Stale-on-Error Resilience)")]
    Safety --> RPC["Solana Mainnet JSON-RPC (PublicNode + Mainnet Failover)"]
    Split --> RPC
```

---

## 📊 How CoinGecko API Is Used

BlinkPay Check integrates **real-time CoinGecko Onchain DEX data** (`backend/app/coingecko_client.py`) with zero mock data in production:

- **Dual-Mode Keyed + Keyless Architecture**:
  - When `COINGECKO_API_KEY` is provided in `.env`, requests route directly to `https://api.coingecko.com/api/v3/onchain` (or `https://pro-api.coingecko.com/api/v3/onchain` when `COINGECKO_PRO=true`) with `x-cg-demo-api-key` / `x-cg-pro-api-key`.
  - When running keyless out-of-the-box (or upon upstream rate limits), the client seamlessly falls back to `https://api.geckoterminal.com/api/v2` backed by a local thread-safe **SQLite TTL cache** (`backend/app/cache.py`) with stale-on-error protection.
- **Endpoints Consumed**:
  - `GET /networks/solana/tokens/{mint}/pools?include=base_token,quote_token,dex` — Resolves canonical USD pricing, `reserve_in_usd` liquidity depth, 24h volume, 1h/24h price change %, and 24h buy/sell transaction counts.
  - `GET /networks/solana/pools/{pool_address}?include=base_token,quote_token,dex` — Supports pasting any raw Raydium/Orca/Meteora DEX pool address directly into the scanner.
  - `GET /search/pools?query={query}&network=solana&include=base_token,quote_token,dex` — Powers long-tail ticker discovery while flagging **unverified lookalike copycat mints** trading under the same ticker.
  - `GET /networks/solana/tokens/{mint}/info` — Retrieves `gt_score`, CoinGecko catalog verification (`coingecko_coin_id`), honeypot intelligence (`is_honeypot`), and holder concentration (`holders.distribution_percentage`).
  - `GET /networks/solana/trending_pools?include=base_token,quote_token,dex` — Populates the live **Trending Long-Tail on Solana** discovery strip.
- **Consumer Financial Calculations Powered by CoinGecko**:
  1. **Retail Swap Impact Preview (`$50`, `$250`, `$1,000`)**: Combines single-sided `reserve_in_usd / 2` constant-product depth, parsed DEX LP fee %, and Token-2022 transfer tax % to show exact effective USD and tokens received.
  2. **Phantom Liquidity Trap Detection**: Flags unverified pools claiming inflated `>$500k` reserves with near-zero 24h volume (`volume_24h < 0.05%` of reserve).
  3. **Cross-Token Payment Protection Buffer (`bps`)**: Dynamically sizes basis-point buffers from live pool slippage + `|price_change_percentage.h1|` volatility so split-bill recipients never receive less than their target USD amount.

---

## ⛓️ How Solana Is Used

BlinkPay Check communicates directly with **Solana Mainnet JSON-RPC** (`https://solana-rpc.publicnode.com` with automatic failover to `https://api.mainnet-beta.solana.com` in `backend/app/solana_rpc.py`):

1. **SPL Token vs. Token-2022 Extension Inspection (`getAccountInfo` `jsonParsed`)**:
   - Distinguishes legacy `SPL Token` (`TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA`) from **`Token-2022`** (`TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb`).
   - Parses `transferFeeConfig` (`newerTransferFee.transferFeeBasisPoints`, e.g., `BERN`'s `269 bps = 2.69%` automatic fee on every swap/transfer), `permanentDelegate`, `nonTransferable` (soulbound), and `defaultAccountState`.
   - Audits `mintAuthority` (*"Can creator print infinite tokens?"*) and `freezeAuthority` (*"Can creator freeze your wallet?"*), intelligently distinguishing regulated fiat-backed issuers (`USDC`, `PYUSD`, `USDT`) from unverified rug-pull risks.
2. **Whale Concentration & Supply Verification (`getTokenLargestAccounts`)**:
   - Computes Top-5 and Top-10 holder concentration against on-chain `supply`, with automatic fallback to CoinGecko Onchain holder distribution when free public RPCs rate-limit mega-cap token scans.
3. **Compliant Solana Pay URIs & Vector QR Codes (`backend/app/split_pay_engine.py`, `qr_svg.py`)**:
   - Generates spec-accurate native SOL (`solana:<recipient>?amount=...&label=...&message=...&memo=...`) and SPL/Token-2022 (`&spl-token=<mint>`) payment URIs rendered into crisp ISO/IEC 18004 SVG QR codes, alongside browser `window.solana` (Phantom / Solflare) wallet connection.
4. **Genuine Solana Actions & Blinks (`v2.1.3`) Wire Transactions (`backend/app/actions_engine.py`)**:
   - Exposes `/actions.json` and `GET/POST` Action endpoints with full CORS + `X-Action-Version: 2.1.3` + `X-Blockchain-Ids: solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp` headers.
   - Fetches finalized `recentBlockhash` (`getLatestBlockhash`) from Solana Mainnet and serializes genuine base64 unsigned Solana Legacy Transactions (`SystemProgram.Transfer` + `SPL Memo v2` `MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr`).

---

## 🚀 Quickstart & Local Setup

### Prerequisites
- **Python 3.11+**
- **Node.js 20+ & npm**

### 1. Configure Environment (Optional — Works 100% Keyless Out-of-the-Box)
```bash
cp .env.example .env
# Optional: Add COINGECKO_API_KEY=... if you have a CoinGecko Demo or Pro API key
```

### 2. Install Python Dependencies & Run Unit Tests
```bash
pip install -r requirements.txt
cd backend
pytest -v
```

### 3. Build the Vue 3 + TypeScript + Tailwind Frontend
```bash
cd ../frontend
npm install
npm run build
```

### 4. Launch the Production Server on Port `8093`
```bash
cd ../backend
uvicorn app.main:app --host 127.0.0.1 --port 8093
```
Open **`http://127.0.0.1:8093`** in your browser.

---

## 🔌 API Reference Summary

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Live server, CoinGecko mode, Solana RPC, and SQLite cache diagnostics |
| `GET` | `/api/consumer/quick-picks` | Curated SPL, Token-2022 tax (`BERN`), regulated (`PYUSD`), and RWA (`PAXG`) presets |
| `GET` | `/api/consumer/trending` | Live CoinGecko Onchain trending long-tail Solana pools |
| `GET` | `/api/consumer/token-check?query=...` | Full 0–100 consumer pre-swap safety report, swap impact tiers & Telegram bot card |
| `POST` | `/api/consumer/split-bill` | Multi-token USD bill split calculator, volatility buffer & Solana Pay SVG QR codes |
| `GET` | `/actions.json` | Solana Actions & Blinks routing manifest |
| `GET/POST` | `/api/actions/check/{mint_or_pool}` | Solana Blink for pre-swap safety attestation & custom USD swap simulation |
| `GET/POST` | `/api/actions/pay-split` | Solana Blink for `$25 / $50 / Custom` cross-token split settlement |

---

## 📄 License

Released under the [MIT License](./LICENSE). Market & DEX pool telemetry **Powered by CoinGecko API**.

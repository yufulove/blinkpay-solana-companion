"""Application configuration, Solana program constants, and curated quick-pick presets."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List


BASE_DIR: Path = Path(__file__).resolve().parent.parent.parent
DATA_DIR: Path = BASE_DIR / "backend" / "data"
FRONTEND_DIST_DIR: Path = BASE_DIR / "frontend" / "dist"

SPL_TOKEN_PROGRAM_ID: str = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN_2022_PROGRAM_ID: str = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
SYSTEM_PROGRAM_ID: str = "11111111111111111111111111111111"
MEMO_PROGRAM_ID: str = "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr"

SOLANA_CAIP2_MAINNET: str = "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp"
SOLANA_ACTION_VERSION: str = "2.1.3"

WRAPPED_SOL_MINT: str = "So11111111111111111111111111111111111111112"
USDC_MINT: str = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"

# Known Solana token directory for reliable symbol -> canonical mint resolution
KNOWN_SOLANA_TOKENS: Dict[str, Dict[str, str]] = {
    "SOL": {
        "mint": WRAPPED_SOL_MINT,
        "symbol": "SOL",
        "name": "Wrapped SOL",
        "tag": "Native Gas & Payments",
        "is_native": "true",
    },
    "USDC": {
        "mint": USDC_MINT,
        "symbol": "USDC",
        "name": "USD Coin",
        "tag": "1:1 USD Settlement",
        "is_native": "false",
    },
    "JUP": {
        "mint": "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
        "symbol": "JUP",
        "name": "Jupiter",
        "tag": "Solana DEX Aggregator",
        "is_native": "false",
    },
    "BONK": {
        "mint": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
        "symbol": "BONK",
        "name": "Bonk",
        "tag": "Community Consumer Token",
        "is_native": "false",
    },
    "BERN": {
        "mint": "CKfatsPMUf8SkiURsDXs7eK6GWb4Jsd6UDbs7twMCWxo",
        "symbol": "BERN",
        "name": "BonkEarn",
        "tag": "Token-2022 Transfer Tax",
        "is_native": "false",
    },
    "PYUSD": {
        "mint": "2b1kV6DkPAnxd5ixfnxCpjxmKwqjjaYmCZfHsFu24GXo",
        "symbol": "PYUSD",
        "name": "PayPal USD",
        "tag": "Token-2022 Regulated",
        "is_native": "false",
    },
    "PAXG": {
        "mint": "5GgRAEmv8ZxF2PR5hY72Qs5x1bnQ6UK2RbTPoqJ3wSwW",
        "symbol": "PAXG",
        "name": "PAX Gold (Solana)",
        "tag": "Tokenized Gold RWA",
        "is_native": "false",
    },
    "RAY": {
        "mint": "4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R",
        "symbol": "RAY",
        "name": "Raydium",
        "tag": "Solana AMM Token",
        "is_native": "false",
    },
}

# Verified regulated issuers whose mint/freeze authorities represent compliance controls rather than rug-pull risk
REGULATED_ISSUER_MINTS: set[str] = {
    USDC_MINT,
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",  # USDT
    "2b1kV6DkPAnxd5ixfnxCpjxmKwqjjaYmCZfHsFu24GXo",  # PYUSD
}

DEFAULT_DEMO_RECIPIENT: str = "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU"


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings loaded from environment variables."""

    app_name: str
    host: str
    port: int
    coingecko_api_key: str
    coingecko_pro: bool
    coingecko_onchain_base: str
    geckoterminal_base: str
    solana_rpc_primary: str
    solana_rpc_fallback: str
    cache_db_path: Path
    pool_cache_ttl_sec: int
    info_cache_ttl_sec: int
    http_timeout_sec: float


def load_settings() -> Settings:
    """Load application settings from environment variables with keyless-safe defaults."""
    api_key = os.getenv("COINGECKO_API_KEY", "").strip()
    is_pro = os.getenv("COINGECKO_PRO", "false").strip().lower() in {"1", "true", "yes"}
    cg_base = (
        "https://pro-api.coingecko.com/api/v3/onchain"
        if is_pro
        else "https://api.coingecko.com/api/v3/onchain"
    )
    cache_path_env = os.getenv("BLINKPAY_CACHE_DB", "").strip()
    cache_db_path = Path(cache_path_env) if cache_path_env else (DATA_DIR / "blinkpay_cache.db")

    return Settings(
        app_name="BlinkPay Check",
        host=os.getenv("BLINKPAY_HOST", "127.0.0.1"),
        port=int(os.getenv("BLINKPAY_PORT", "8093")),
        coingecko_api_key=api_key,
        coingecko_pro=is_pro,
        coingecko_onchain_base=cg_base,
        geckoterminal_base=os.getenv(
            "GECKOTERMINAL_BASE_URL", "https://api.geckoterminal.com/api/v2"
        ).rstrip("/"),
        solana_rpc_primary=os.getenv(
            "SOLANA_RPC_PRIMARY", "https://solana-rpc.publicnode.com"
        ).rstrip("/"),
        solana_rpc_fallback=os.getenv(
            "SOLANA_RPC_FALLBACK", "https://api.mainnet-beta.solana.com"
        ).rstrip("/"),
        cache_db_path=cache_db_path,
        pool_cache_ttl_sec=int(os.getenv("POOL_CACHE_TTL_SEC", "90")),
        info_cache_ttl_sec=int(os.getenv("INFO_CACHE_TTL_SEC", "300")),
        http_timeout_sec=float(os.getenv("HTTP_TIMEOUT_SEC", "12.0")),
    )


def get_quick_picks() -> List[Dict[str, str]]:
    """Return curated quick-pick tokens covering SPL, Token-2022 transfer tax, stablecoins, and RWA Gold."""
    ordered_keys = ["BONK", "BERN", "JUP", "PAXG", "PYUSD", "SOL", "RAY"]
    return [KNOWN_SOLANA_TOKENS[k] for k in ordered_keys if k in KNOWN_SOLANA_TOKENS]

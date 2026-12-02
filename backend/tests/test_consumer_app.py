"""Comprehensive unit tests for BlinkPay Check (100% mocked HTTP, zero live network calls)."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any, Dict

import httpx
import pytest
from fastapi.testclient import TestClient

from app.cache import SQLiteTTLCache
from app.coingecko_client import CoinGeckoOnchainClient
from app.config import (
    SOLANA_ACTION_VERSION,
    SOLANA_CAIP2_MAINNET,
    SPL_TOKEN_PROGRAM_ID,
    TOKEN_2022_PROGRAM_ID,
    USDC_MINT,
    WRAPPED_SOL_MINT,
    Settings,
)
from app.main import create_app
from app.qr_svg import render_solana_pay_qr_svg
from app.safety_engine import (
    SafetyCheckService,
    compute_swap_impacts,
    evaluate_safety_factors,
)
from app.schemas import TokenExtensionInfo
from app.solana_rpc import (
    SolanaRPCClient,
    b58decode,
    build_unsigned_solana_tx_base64,
    is_valid_solana_pubkey,
)
from app.split_pay_engine import (
    SplitPayService,
    build_solana_pay_uri,
    compute_protection_buffer_bps,
)
from app.actions_engine import SolanaActionsService

BONK_MINT = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
BERN_MINT = "CKfatsPMUf8SkiURsDXs7eK6GWb4Jsd6UDbs7twMCWxo"
FAKE_RUG_MINT = "8C9eVFUMvLQNFx3m9S9Fn5fHSMFjsyX17mawN7AWXegs"
DEMO_WALLET = "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU"
MOCK_BLOCKHASH = "4vJ9JU1bJJE96FWSJKvHsmmFADCg4gpZQff4P3bkLKi"


def _make_test_settings(tmp_path: Path, api_key: str = "") -> Settings:
    return Settings(
        app_name="BlinkPay Check Test",
        host="127.0.0.1",
        port=8093,
        coingecko_api_key=api_key,
        coingecko_pro=False,
        coingecko_onchain_base="https://api.coingecko.com/api/v3/onchain",
        geckoterminal_base="https://api.geckoterminal.com/api/v2",
        solana_rpc_primary="https://solana-rpc.publicnode.com",
        solana_rpc_fallback="https://api.mainnet-beta.solana.com",
        cache_db_path=tmp_path / "test_cache.db",
        pool_cache_ttl_sec=60,
        info_cache_ttl_sec=60,
        http_timeout_sec=5.0,
    )


def _mock_pool_payload(
    mint: str,
    symbol: str,
    name: str,
    price_usd: str,
    reserve_usd: str,
    vol_24h: str = "1850000.0",
    h1_pct: str = "1.4",
    cg_id: str | None = "bonk",
    decimals: int = 5,
) -> Dict[str, Any]:
    return {
        "data": [
            {
                "id": f"solana_pool_{symbol.lower()}",
                "type": "pool",
                "attributes": {
                    "address": f"PoolAddr{symbol}111111111111111111111111111",
                    "name": f"{symbol} / USDC 0.25%",
                    "base_token_price_usd": price_usd,
                    "quote_token_price_usd": "1.0000",
                    "reserve_in_usd": reserve_usd,
                    "fdv_usd": "950000000",
                    "market_cap_usd": "820000000",
                    "pool_created_at": "2024-01-15T00:00:00Z",
                    "price_change_percentage": {"h1": h1_pct, "h24": "4.25"},
                    "transactions": {"h24": {"buys": 4200, "sells": 3950}},
                    "volume_usd": {"h24": vol_24h},
                },
                "relationships": {
                    "base_token": {"data": {"id": f"solana_{mint}", "type": "token"}},
                    "quote_token": {"data": {"id": f"solana_{USDC_MINT}", "type": "token"}},
                    "dex": {"data": {"id": "raydium", "type": "dex"}},
                },
            }
        ],
        "included": [
            {
                "id": f"solana_{mint}",
                "type": "token",
                "attributes": {
                    "address": mint,
                    "name": name,
                    "symbol": symbol,
                    "decimals": decimals,
                    "image_url": f"https://example.com/{symbol.lower()}.png",
                    "coingecko_coin_id": cg_id,
                },
            }
        ],
    }


@pytest.fixture()
def mocked_client_app(tmp_path: Path) -> TestClient:
    """Create a FastAPI TestClient wired entirely to an in-memory httpx.MockTransport."""
    settings = _make_test_settings(tmp_path)
    cache = SQLiteTTLCache(settings.cache_db_path)

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)

        # Mock CoinGecko / GeckoTerminal Onchain endpoints
        if f"/tokens/{BONK_MINT}/pools" in url:
            return httpx.Response(
                200,
                json=_mock_pool_payload(
                    BONK_MINT, "BONK", "Bonk", "0.000025", "12500000.0", "8500000.0", "0.8", "bonk", 5
                ),
            )
        if f"/tokens/{BERN_MINT}/pools" in url:
            return httpx.Response(
                200,
                json=_mock_pool_payload(
                    BERN_MINT,
                    "BERN",
                    "BonkEarn",
                    "0.000042",
                    "185000.0",
                    "42000.0",
                    "2.2",
                    "bonkearn",
                    5,
                ),
            )
        if f"/tokens/{WRAPPED_SOL_MINT}/pools" in url:
            return httpx.Response(
                200,
                json=_mock_pool_payload(
                    WRAPPED_SOL_MINT,
                    "SOL",
                    "Wrapped SOL",
                    "160.00",
                    "85000000.0",
                    "145000000.0",
                    "1.2",
                    "solana",
                    9,
                ),
            )
        if f"/tokens/{USDC_MINT}/pools" in url:
            return httpx.Response(
                200,
                json=_mock_pool_payload(
                    USDC_MINT,
                    "USDC",
                    "USD Coin",
                    "1.0000",
                    "95000000.0",
                    "210000000.0",
                    "0.01",
                    "usd-coin",
                    6,
                ),
            )
        if "/info" in url:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "attributes": {
                            "gt_score": 86.4,
                            "coingecko_coin_id": "bonk",
                            "is_honeypot": False,
                            "holders": {
                                "count": 780000,
                                "distribution_percentage": {"top_10": "28.4"},
                            },
                        }
                    }
                },
            )

        # Mock Solana Mainnet JSON-RPC
        if request.method == "POST" and "solana" in url:
            import json as _json

            rpc_req = _json.loads(request.content.decode("utf-8"))
            method = rpc_req["method"]
            params = rpc_req.get("params") or []

            if method == "getLatestBlockhash":
                return httpx.Response(
                    200,
                    json={"jsonrpc": "2.0", "id": 1, "result": {"value": {"blockhash": MOCK_BLOCKHASH}}},
                )

            if method == "getTokenLargestAccounts":
                return httpx.Response(
                    200,
                    json={
                        "jsonrpc": "2.0",
                        "id": 1,
                        "result": {
                            "value": [
                                {"uiAmount": 4_000_000.0},
                                {"uiAmount": 3_000_000.0},
                                {"uiAmount": 2_500_000.0},
                                {"uiAmount": 2_000_000.0},
                                {"uiAmount": 1_500_000.0},
                            ]
                        },
                    },
                )

            if method == "getAccountInfo":
                mint_target = params[0]
                if mint_target == BERN_MINT:
                    return httpx.Response(
                        200,
                        json={
                            "jsonrpc": "2.0",
                            "id": 1,
                            "result": {
                                "value": {
                                    "owner": TOKEN_2022_PROGRAM_ID,
                                    "data": {
                                        "program": "spl-token-2022",
                                        "parsed": {
                                            "type": "mint",
                                            "info": {
                                                "decimals": 5,
                                                "supply": "10000000000000",  # 100,000,000 UI
                                                "mintAuthority": None,
                                                "freezeAuthority": None,
                                                "extensions": [
                                                    {
                                                        "extension": "transferFeeConfig",
                                                        "state": {
                                                            "newerTransferFee": {
                                                                "epoch": 698,
                                                                "maximumFee": 3906250000000,
                                                                "transferFeeBasisPoints": 269,
                                                            },
                                                            "transferFeeConfigAuthority": DEMO_WALLET,
                                                        },
                                                    }
                                                ],
                                            },
                                        },
                                    },
                                }
                            },
                        },
                    )
                if mint_target == USDC_MINT:
                    return httpx.Response(
                        200,
                        json={
                            "jsonrpc": "2.0",
                            "id": 1,
                            "result": {
                                "value": {
                                    "owner": SPL_TOKEN_PROGRAM_ID,
                                    "data": {
                                        "program": "spl-token",
                                        "parsed": {
                                            "type": "mint",
                                            "info": {
                                                "decimals": 6,
                                                "supply": "5000000000000000",
                                                "mintAuthority": DEMO_WALLET,
                                                "freezeAuthority": DEMO_WALLET,
                                            },
                                        },
                                    },
                                }
                            },
                        },
                    )
                return httpx.Response(
                    200,
                    json={
                        "jsonrpc": "2.0",
                        "id": 1,
                        "result": {
                            "value": {
                                "owner": SPL_TOKEN_PROGRAM_ID,
                                "data": {
                                    "program": "spl-token",
                                    "parsed": {
                                        "type": "mint",
                                        "info": {
                                            "decimals": 5,
                                            "supply": "10000000000000",  # 100,000,000 UI
                                            "mintAuthority": None,
                                            "freezeAuthority": None,
                                        },
                                    },
                                },
                            }
                        },
                    },
                )

        return httpx.Response(404, json={"error": "unhandled mock url"})

    transport = httpx.MockTransport(handler)
    mock_http = httpx.AsyncClient(transport=transport)

    app = create_app(custom_settings=settings)
    cg = CoinGeckoOnchainClient(settings=settings, cache=cache, http_client=mock_http)
    rpc = SolanaRPCClient(settings=settings, cache=cache, http_client=mock_http)
    safety_svc = SafetyCheckService(cg_client=cg, rpc_client=rpc)
    split_svc = SplitPayService(cg_client=cg, rpc_client=rpc)
    actions_svc = SolanaActionsService(safety_service=safety_svc, split_service=split_svc, rpc_client=rpc)

    app.state.cg_client = cg
    app.state.rpc_client = rpc
    app.state.safety_service = safety_svc
    app.state.split_service = split_svc
    app.state.actions_service = actions_svc

    return TestClient(app)


# --- 1. Safety Traffic-Light Scoring & Risk Engine Tests ---


def test_safety_scoring_green_safe_token() -> None:
    score, grade, light, verdict, factors, bullets = evaluate_safety_factors(
        mint_address=BONK_MINT,
        symbol="BONK",
        coingecko_coin_id="bonk",
        reserve_in_usd=12_500_000.0,
        volume_24h_usd=8_500_000.0,
        mint_authority_active=False,
        freeze_authority_active=False,
        top_5_whale_pct=14.5,
        top_10_whale_pct=24.0,
        extensions=TokenExtensionInfo(),
    )
    assert score >= 90
    assert grade == "A+"
    assert light == "GREEN"
    assert verdict == "SAFE"
    assert any("Fixed Supply" in b for b in bullets)


def test_safety_scoring_red_danger_mint_freeze_and_micro_liquidity() -> None:
    score, grade, light, verdict, _, bullets = evaluate_safety_factors(
        mint_address=FAKE_RUG_MINT,
        symbol="RUG",
        coingecko_coin_id=None,
        reserve_in_usd=1_800.0,
        volume_24h_usd=400.0,
        mint_authority_active=True,
        freeze_authority_active=True,
        top_5_whale_pct=82.0,
        top_10_whale_pct=94.0,
        extensions=TokenExtensionInfo(),
    )
    assert score < 20
    assert grade == "F"
    assert light == "RED"
    assert verdict == "DANGER"
    assert any("Freeze" in b for b in bullets)


def test_safety_scoring_detects_phantom_liquidity_spoof_trap() -> None:
    score, grade, light, verdict, factors, _ = evaluate_safety_factors(
        mint_address=FAKE_RUG_MINT,
        symbol="PAXG",
        coingecko_coin_id=None,
        reserve_in_usd=427_000_000.0,
        volume_24h_usd=120.0,  # Phantom single-sided TVL with near-zero volume
        mint_authority_active=False,
        freeze_authority_active=False,
        top_5_whale_pct=40.0,
        top_10_whale_pct=55.0,
        extensions=TokenExtensionInfo(),
    )
    assert any(f.label == "Phantom Liquidity Trap" and f.status == "FAIL" for f in factors)
    assert score < 45
    assert light == "RED"
    assert verdict == "DANGER"


# --- 2. Token-2022 Extension & Swap Impact Tests ---


def test_token_2022_transfer_fee_extension_parsing() -> None:
    raw_extensions = [
        {
            "extension": "transferFeeConfig",
            "state": {
                "newerTransferFee": {
                    "epoch": 698,
                    "maximumFee": 3906250000000,
                    "transferFeeBasisPoints": 269,
                },
                "transferFeeConfigAuthority": DEMO_WALLET,
            },
        },
        {"extension": "permanentDelegate", "state": {"delegate": DEMO_WALLET}},
    ]
    parsed = SolanaRPCClient.parse_extensions(raw_extensions)
    assert parsed.has_transfer_fee is True
    assert parsed.transfer_fee_bps == 269
    assert parsed.transfer_fee_pct == pytest.approx(2.69)
    assert parsed.permanent_delegate == DEMO_WALLET
    assert "transferFeeConfig" in parsed.detected_extensions


def test_retail_swap_impact_tiers_include_token_2022_tax_and_pool_depth() -> None:
    tiers = compute_swap_impacts(
        price_usd=0.01,
        reserve_in_usd=20_000.0,  # $10,000 single-sided liquidity
        dex_fee_pct=0.25,
        transfer_fee_bps=269,  # 2.69% Token-2022 tax
    )
    assert [t.trade_usd for t in tiers] == [50.0, 250.0, 1000.0]
    # $1,000 swap against $10k single-sided depth has ~9.09% impact + 0.25% DEX fee + 2.69% tax
    tier_1000 = tiers[2]
    assert tier_1000.price_impact_pct == pytest.approx(9.091, abs=0.01)
    assert tier_1000.token_tax_pct == pytest.approx(2.69)
    assert tier_1000.effective_usd_received < 890.0
    assert tier_1000.warning_level == "HIGH"


# --- 3. Cross-Token Split-Bill Buffer Math & Solana Pay URI Tests ---


def test_split_bill_buffer_math_usdc_zero_vs_volatile_token_2022() -> None:
    usdc_buffers = compute_protection_buffer_bps(
        is_direct_usdc=True,
        per_person_usd=40.0,
        reserve_in_usd=50_000_000.0,
        dex_fee_pct=0.05,
        price_change_h1_pct=0.01,
        token_2022_tax_bps=0,
        extra_safety_buffer_bps=25,
    )
    assert usdc_buffers == (0, 0, 0, 0, 0)

    bern_buffers = compute_protection_buffer_bps(
        is_direct_usdc=False,
        per_person_usd=40.0,
        reserve_in_usd=50_000.0,
        dex_fee_pct=0.25,
        price_change_h1_pct=-2.4,  # 2.4% 1h move -> 60 bps volatility buffer
        token_2022_tax_bps=269,
        extra_safety_buffer_bps=25,
    )
    dex_bps, vol_bps, tax_bps, extra_bps, total_bps = bern_buffers
    assert dex_bps > 25
    assert vol_bps == 60
    assert tax_bps == 269
    assert extra_bps == 25
    assert total_bps == dex_bps + vol_bps + tax_bps + extra_bps


def test_solana_pay_uri_native_sol_vs_spl_token_and_qr_svg() -> None:
    sol_uri = build_solana_pay_uri(
        recipient_wallet=DEMO_WALLET,
        formatted_amount="0.2525",
        mint_address=WRAPPED_SOL_MINT,
        is_native_sol=True,
        label="BlinkPay: Tokyo Dinner",
        message="1/3 share",
        memo="BLINKPAY-TOKYO-3W",
    )
    assert sol_uri.startswith(f"solana:{DEMO_WALLET}?amount=0.2525&")
    assert "spl-token=" not in sol_uri
    assert "label=BlinkPay%3A%20Tokyo%20Dinner" in sol_uri

    spl_uri = build_solana_pay_uri(
        recipient_wallet=DEMO_WALLET,
        formatted_amount="40",
        mint_address=USDC_MINT,
        is_native_sol=False,
        label="BlinkPay: Tokyo Dinner",
        message="1/3 share",
        memo="BLINKPAY-TOKYO-3W",
    )
    assert f"spl-token={USDC_MINT}" in spl_uri

    svg = render_solana_pay_qr_svg(spl_uri)
    assert svg.startswith("<svg ")
    assert 'role="img"' in svg
    assert "<path " in svg


def test_solana_pay_uri_rejects_invalid_base58_wallet() -> None:
    assert is_valid_solana_pubkey(DEMO_WALLET) is True
    assert is_valid_solana_pubkey("0OIlInvalidBase58WalletAddress12345") is False
    with pytest.raises(ValueError, match="Invalid Solana recipient"):
        build_solana_pay_uri(
            recipient_wallet="0OIlInvalidBase58WalletAddress12345",
            formatted_amount="10",
            mint_address=USDC_MINT,
            is_native_sol=False,
            label="Test",
            message="Msg",
            memo="Memo",
        )


def test_base58_system_program_all_ones_decodes_to_32_zero_bytes() -> None:
    decoded = b58decode("11111111111111111111111111111111")
    assert decoded == b"\x00" * 32

    tx_b64 = build_unsigned_solana_tx_base64(
        payer_pubkey=DEMO_WALLET,
        recent_blockhash=MOCK_BLOCKHASH,
        memo_text="BlinkPay|unit-test",
        recipient_pubkey=BONK_MINT,
        lamports=250_000_000,
    )
    raw_tx = base64.b64decode(tx_b64)
    # First byte is compact-u16 signature count (1), followed by 64 zero signature bytes
    assert raw_tx[0] == 1
    assert raw_tx[1:65] == b"\x00" * 64
    assert b"BlinkPay|unit-test" in raw_tx


# --- 4. CoinGecko Keyed Fallback & SQLite Cache Resilience Test ---


@pytest.mark.anyio
async def test_coingecko_keyed_failure_falls_back_to_geckoterminal_and_caches(tmp_path: Path) -> None:
    settings = _make_test_settings(tmp_path, api_key="invalid-demo-key")
    cache = SQLiteTTLCache(settings.cache_db_path)
    calls: list[str] = []

    def fallback_handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if "api.coingecko.com" in str(request.url):
            return httpx.Response(401, json={"error": "invalid api key"})
        return httpx.Response(
            200,
            json=_mock_pool_payload(BONK_MINT, "BONK", "Bonk", "0.000025", "12500000.0"),
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(fallback_handler)) as http_client:
        cg = CoinGeckoOnchainClient(settings=settings, cache=cache, http_client=http_client)
        first = await cg.resolve_token_and_pool("BONK")
        second = await cg.resolve_token_and_pool("BONK")

    assert first.symbol == "BONK"
    assert first.market.data_source == "geckoterminal_onchain_v2"
    assert "(cached)" in second.market.data_source
    # First call tried CoinGecko API v3 then GeckoTerminal v2 (2 HTTP calls); second hit SQLite cache (0 extra calls)
    assert len(calls) == 2


# --- 5. End-to-End FastAPI Endpoint & Solana Actions Spec Tests ---


def test_api_token_check_spl_and_token_2022_endpoints(mocked_client_app: TestClient) -> None:
    resp_bonk = mocked_client_app.get("/api/consumer/token-check?query=BONK")
    assert resp_bonk.status_code == 200
    bonk_data = resp_bonk.json()
    assert bonk_data["symbol"] == "BONK"
    assert bonk_data["traffic_light"] == "GREEN"
    assert bonk_data["authority"]["program_type"] == "SPL Token"
    assert len(bonk_data["swap_impacts"]) == 3
    assert "Powered by CoinGecko" in bonk_data["telegram_alert_card"]

    resp_bern = mocked_client_app.get(f"/api/consumer/token-check?query={BERN_MINT}")
    assert resp_bern.status_code == 200
    bern_data = resp_bern.json()
    assert bern_data["symbol"] == "BERN"
    assert bern_data["authority"]["program_type"] == "Token-2022"
    assert bern_data["authority"]["token_extensions"]["transfer_fee_bps"] == 269
    assert bern_data["swap_impacts"][1]["token_tax_pct"] == pytest.approx(2.69)


def test_api_split_bill_cross_token_quotes_endpoint(mocked_client_app: TestClient) -> None:
    resp = mocked_client_app.post(
        "/api/consumer/split-bill",
        json={
            "title": "Team Dinner Tokyo",
            "total_bill_usd": 120.0,
            "split_ways": 3,
            "recipient_wallet": DEMO_WALLET,
            "accepted_tokens": ["USDC", "SOL", "BERN"],
            "extra_safety_buffer_bps": 25,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["per_person_usd"] == 40.0
    assert len(data["quotes"]) == 3

    usdc_q, sol_q, bern_q = data["quotes"]
    assert usdc_q["total_buffer_bps"] == 0
    assert usdc_q["formatted_token_amount"] == "40"
    assert f"spl-token={USDC_MINT}" in usdc_q["solana_pay_uri"]

    assert sol_q["is_native_sol"] is True
    assert "spl-token=" not in sol_q["solana_pay_uri"]
    assert sol_q["total_buffer_bps"] > 0

    assert bern_q["token_2022_tax_bps"] == 269
    assert bern_q["protected_usd_value"] > 41.0


def test_actions_json_and_cors_spec_headers(mocked_client_app: TestClient) -> None:
    resp = mocked_client_app.get("/actions.json")
    assert resp.status_code == 200
    assert resp.headers["Access-Control-Allow-Origin"] == "*"
    assert resp.headers["X-Action-Version"] == SOLANA_ACTION_VERSION
    assert resp.headers["X-Blockchain-Ids"] == SOLANA_CAIP2_MAINNET
    rules = resp.json()["rules"]
    assert any(r["apiPath"] == "/api/actions/check/*" for r in rules)


def test_solana_actions_get_and_post_safety_blink(mocked_client_app: TestClient) -> None:
    get_resp = mocked_client_app.get(f"/api/actions/check/{BONK_MINT}")
    assert get_resp.status_code == 200
    assert get_resp.headers["X-Action-Version"] == SOLANA_ACTION_VERSION
    assert get_resp.headers["X-Blockchain-Ids"] == SOLANA_CAIP2_MAINNET
    payload = get_resp.json()
    assert payload["type"] == "action"
    assert "SAFE" in payload["title"]
    assert len(payload["links"]["actions"]) == 3

    post_resp = mocked_client_app.post(
        f"/api/actions/check/{BONK_MINT}?amount_usd=50",
        json={"account": DEMO_WALLET},
    )
    assert post_resp.status_code == 200
    post_data = post_resp.json()
    assert post_data["type"] == "transaction"
    decoded_tx = base64.b64decode(post_data["transaction"])
    assert len(decoded_tx) > 100
    assert b"BlinkPayCheck" in decoded_tx


def test_solana_actions_get_and_post_pay_split_blink(mocked_client_app: TestClient) -> None:
    get_resp = mocked_client_app.get(
        f"/api/actions/pay-split?recipient={DEMO_WALLET}&title=Ramen+Split&token=SOL&split_usd=40"
    )
    assert get_resp.status_code == 200
    assert get_resp.headers["Access-Control-Allow-Origin"] == "*"
    body = get_resp.json()
    assert body["type"] == "action"
    assert len(body["links"]["actions"]) == 3

    post_resp = mocked_client_app.post(
        f"/api/actions/pay-split?recipient={DEMO_WALLET}&title=Ramen+Split&token=SOL&amount_usd=40",
        json={"account": BONK_MINT},  # Valid distinct 32-byte payer pubkey
    )
    assert post_resp.status_code == 200
    tx_payload = post_resp.json()
    assert tx_payload["type"] == "transaction"
    assert len(base64.b64decode(tx_payload["transaction"])) > 120

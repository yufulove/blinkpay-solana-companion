"""FastAPI entry point for BlinkPay Check (Consumer Pre-Swap Safety, Split Pay & Solana Blinks)."""

from __future__ import annotations

import logging
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.actions_engine import (
    SOLANA_ACTIONS_HEADERS,
    SolanaActionsService,
    build_actions_json,
    render_traffic_light_icon_svg,
)
from app.cache import SQLiteTTLCache
from app.coingecko_client import CoinGeckoOnchainClient
from app.config import (
    DEFAULT_DEMO_RECIPIENT,
    FRONTEND_DIST_DIR,
    Settings,
    get_quick_picks,
    load_settings,
)
from app.safety_engine import SafetyCheckService
from app.schemas import (
    ActionGetResponse,
    ActionPostRequest,
    ActionPostResponse,
    ActionsJsonResponse,
    SplitBillRequest,
    SplitBillResponse,
    TokenSafetyCheckResponse,
    TrendingTokenItem,
)
from app.solana_rpc import SolanaRPCClient
from app.split_pay_engine import SplitPayService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("blinkpay.main")


def create_app(custom_settings: Optional[Settings] = None) -> FastAPI:
    """Create and configure the BlinkPay Check FastAPI application."""
    settings = custom_settings or load_settings()
    cache = SQLiteTTLCache(settings.cache_db_path)
    cg_client = CoinGeckoOnchainClient(settings=settings, cache=cache)
    rpc_client = SolanaRPCClient(settings=settings, cache=cache)

    safety_service = SafetyCheckService(cg_client=cg_client, rpc_client=rpc_client)
    split_service = SplitPayService(cg_client=cg_client, rpc_client=rpc_client)
    actions_service = SolanaActionsService(
        safety_service=safety_service,
        split_service=split_service,
        rpc_client=rpc_client,
    )

    app = FastAPI(
        title="BlinkPay Check — Solana Consumer Companion",
        description=(
            "1-Tap Pre-Swap Token Safety Traffic Light, Cross-Token Bill Split & Solana Pay QR, "
            "and Solana Actions/Blinks powered by CoinGecko Onchain API & Solana Mainnet RPC."
        ),
        version=__version__,
    )

    # Expose services on app.state for dependency override / clean unit testing
    app.state.settings = settings
    app.state.cache = cache
    app.state.cg_client = cg_client
    app.state.rpc_client = rpc_client
    app.state.safety_service = safety_service
    app.state.split_service = split_service
    app.state.actions_service = actions_service

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["X-Action-Version", "X-Blockchain-Ids"],
    )

    def _base_url(request: Request) -> str:
        return str(request.base_url).rstrip("/")

    @app.get("/api/health")
    async def health_check() -> Dict[str, object]:
        return {
            "status": "ok",
            "app": settings.app_name,
            "version": __version__,
            "port": settings.port,
            "coingecko_mode": app.state.cg_client.mode_label,
            "solana_rpc_primary": settings.solana_rpc_primary,
            "solana_rpc_fallback": settings.solana_rpc_fallback,
            "cache_entries": app.state.cache.count_entries(),
            "frontend_built": (FRONTEND_DIST_DIR / "index.html").exists(),
        }

    @app.get("/api/consumer/quick-picks")
    async def list_quick_picks() -> Dict[str, List[Dict[str, str]]]:
        return {"items": get_quick_picks()}

    @app.get("/api/consumer/trending", response_model=List[TrendingTokenItem])
    async def list_trending_tokens(
        limit: int = Query(default=6, ge=1, le=15),
    ) -> List[TrendingTokenItem]:
        try:
            return await app.state.cg_client.get_trending_pools(limit=limit)
        except Exception as exc:
            logger.error("Trending pools error: %s", exc)
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/consumer/token-check", response_model=TokenSafetyCheckResponse)
    async def consumer_token_check(
        request: Request,
        query: str = Query(..., min_length=1, max_length=80, description="Mint, pool, or symbol"),
    ) -> TokenSafetyCheckResponse:
        try:
            return await app.state.safety_service.check_token(
                query=query, base_url=_base_url(request)
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except Exception as exc:
            logger.error("Token safety check failed for query=%s: %s", query, exc)
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/api/consumer/split-bill", response_model=SplitBillResponse)
    async def consumer_split_bill(
        request: Request,
        payload: SplitBillRequest,
    ) -> SplitBillResponse:
        try:
            return await app.state.split_service.calculate_split(
                req=payload, base_url=_base_url(request)
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except Exception as exc:
            logger.error("Split bill calculation failed: %s", exc)
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    # --- Solana Actions & Blinks Spec Routes ---

    @app.options("/actions.json")
    @app.options("/api/actions/pay-split")
    @app.options("/api/actions/check/{mint_or_pool}")
    async def solana_actions_options(mint_or_pool: Optional[str] = None) -> Response:
        return Response(status_code=204, headers=SOLANA_ACTIONS_HEADERS)

    @app.get("/actions.json", response_model=ActionsJsonResponse)
    async def get_actions_manifest() -> JSONResponse:
        manifest = build_actions_json()
        return JSONResponse(content=manifest.model_dump(), headers=SOLANA_ACTIONS_HEADERS)

    @app.get("/api/actions/icon/{light}.svg")
    async def get_action_fallback_icon(
        light: str,
        grade: str = Query(default="OK", max_length=4),
    ) -> Response:
        svg = render_traffic_light_icon_svg(light=light, grade=grade)
        return Response(
            content=svg,
            media_type="image/svg+xml",
            headers=SOLANA_ACTIONS_HEADERS,
        )

    @app.get("/api/actions/check/{mint_or_pool}", response_model=ActionGetResponse)
    async def get_action_token_check(
        request: Request,
        mint_or_pool: str,
    ) -> JSONResponse:
        try:
            res = await app.state.actions_service.get_safety_blink(
                mint_or_pool=mint_or_pool, base_url=_base_url(request)
            )
            return JSONResponse(
                content=res.model_dump(exclude_none=True),
                headers=SOLANA_ACTIONS_HEADERS,
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except Exception as exc:
            logger.error("GET Solana Action check failed for %s: %s", mint_or_pool, exc)
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/api/actions/check/{mint_or_pool}", response_model=ActionPostResponse)
    async def post_action_token_check(
        request: Request,
        mint_or_pool: str,
        body: ActionPostRequest,
        amount_usd: float = Query(default=50.0, gt=0.1, le=100_000.0),
    ) -> JSONResponse:
        try:
            res = await app.state.actions_service.post_safety_blink(
                mint_or_pool=mint_or_pool,
                account=body.account,
                amount_usd=amount_usd,
                base_url=_base_url(request),
            )
            return JSONResponse(
                content=res.model_dump(exclude_none=True),
                headers=SOLANA_ACTIONS_HEADERS,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except Exception as exc:
            logger.error("POST Solana Action check failed for %s: %s", mint_or_pool, exc)
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/actions/pay-split", response_model=ActionGetResponse)
    async def get_action_pay_split(
        request: Request,
        recipient: str = Query(default=DEFAULT_DEMO_RECIPIENT),
        title: str = Query(default="Team Dinner Shibuya"),
        token: str = Query(default="SOL"),
        split_usd: float = Query(default=40.0, gt=0.1, le=100_000.0),
    ) -> JSONResponse:
        try:
            res = await app.state.actions_service.get_split_pay_blink(
                recipient=recipient,
                title=title,
                token=token,
                split_usd=split_usd,
                base_url=_base_url(request),
            )
            return JSONResponse(
                content=res.model_dump(exclude_none=True),
                headers=SOLANA_ACTIONS_HEADERS,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            logger.error("GET Solana Action pay-split failed: %s", exc)
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/api/actions/pay-split", response_model=ActionPostResponse)
    async def post_action_pay_split(
        request: Request,
        body: ActionPostRequest,
        recipient: str = Query(default=DEFAULT_DEMO_RECIPIENT),
        title: str = Query(default="Team Dinner Shibuya"),
        token: str = Query(default="SOL"),
        amount_usd: float = Query(default=40.0, gt=0.1, le=100_000.0),
    ) -> JSONResponse:
        try:
            res = await app.state.actions_service.post_split_pay_blink(
                account=body.account,
                recipient=recipient,
                title=title,
                token=token,
                amount_usd=amount_usd,
                base_url=_base_url(request),
            )
            return JSONResponse(
                content=res.model_dump(exclude_none=True),
                headers=SOLANA_ACTIONS_HEADERS,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            logger.error("POST Solana Action pay-split failed: %s", exc)
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    # --- Vue 3 SPA Static Asset Serving ---

    assets_dir = FRONTEND_DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str) -> Response:
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found.")
        candidate = (FRONTEND_DIST_DIR / full_path).resolve()
        if (
            full_path
            and str(candidate).startswith(str(FRONTEND_DIST_DIR.resolve()))
            and candidate.is_file()
        ):
            return FileResponse(str(candidate))
        index_file = FRONTEND_DIST_DIR / "index.html"
        if index_file.is_file():
            return FileResponse(str(index_file))
        return JSONResponse(
            status_code=200,
            content={
                "app": settings.app_name,
                "message": "Frontend bundle not built yet. Run 'npm run build' inside frontend/.",
            },
        )

    return app


app = create_app()

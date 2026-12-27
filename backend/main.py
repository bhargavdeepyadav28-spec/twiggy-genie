"""Twiggy Genie FastAPI application: REST API, SSE streams, authenticated MCP /mcp, and static SPA."""

from __future__ import annotations

import mimetypes
from collections import OrderedDict
from time import monotonic
import os
from contextlib import asynccontextmanager
from typing import Any

# Ensure Windows Python registries never serve JS/CSS as text/plain
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/jpeg", ".jpg")
mimetypes.add_type("image/jpeg", ".jpeg")
mimetypes.add_type("image/svg+xml", ".svg")

import jwt
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.routing import Route

from . import commerce, genie_agent
from .commerce import CommerceError
from .config import (
    ALLOWED_ORIGINS,
    CITY_COORDINATES,
    FRONTEND_DIR,
    GEMINI_MODEL,
    ORDER_STEP_SECONDS,
    SECRET_KEY_IS_EPHEMERAL,
)
from .db import init_db
from .mcp_server import build_mcp_asgi_app, list_mcp_tools_metadata, mcp_server
from .security import decode_access_token, extract_bearer_token
from .routes import catalogue, auth, addresses, chat, system, cart, orders, groups


# --- App Lifecycle ---

_mcp_asgi_app = build_mcp_asgi_app()
_seed_stats: dict[str, int] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _seed_stats
    _seed_stats = init_db()
    async with mcp_server.session_manager.run():
        yield


app = FastAPI(
    title="Twiggy Genie API & MCP Server",
    description="AI-powered Indian food delivery platform with authenticated Streamable HTTP MCP endpoint.",
    version="7.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o for o in ALLOWED_ORIGINS if o != "*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(CommerceError)
async def commerce_error_handler(request: Request, exc: CommerceError):
    return JSONResponse(status_code=exc.status_code, content=exc.to_dict())


@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError):
    return JSONResponse(
        status_code=400,
        content={
            "ok": False,
            "error_code": "VALIDATION_ERROR",
            "message": str(exc),
            "details": {},
        },
    )


# --- Auth Dependencies ---


def _user_from_token_param_or_header(
    authorization: str | None, query_token: str | None
) -> dict[str, Any]:
    token = extract_bearer_token(authorization) or (query_token.strip() if query_token else None)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required.")
    try:
        payload = decode_access_token(token)
        return commerce.get_user_profile(str(payload["sub"]))
    except (jwt.PyJWTError, CommerceError) as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token.")


# --- Health & Meta ---


@app.get("/api/health")
def health():
    return {
        "ok": True,
        "service": "twiggy-genie",
        "dataset": _seed_stats or init_db(),
        "supported_cities_count": len(CITY_COORDINATES),
        "simulated_demo": True,
        "mcp_endpoint": "/mcp",
        "mcp_transport": "streamable-http",
        "gemini_configured": bool(genie_agent.get_active_gemini_key()),
        "gemini_model": GEMINI_MODEL,
        "ephemeral_secret_key": SECRET_KEY_IS_EPHEMERAL,
        "order_step_seconds": ORDER_STEP_SECONDS,
    }


# Bound authentication and model traffic on single-worker demo deployments.
_limits = OrderedDict()
_budgets = {"/api/stt": 12,"/api/auth/login": 30, "/api/auth/register": 20, "/api/eval/token": 60,
            "/api/genie/chat": 60, "/api/genie/chat/stream": 60, "/api/location/reverse-geocode": 60, "/api/auth/change-password": 20, "/api/groups": 30}


@app.middleware("http")
async def add_permissions_policy_header(request: Request, call_next):
    path = request.url.path.rstrip("/")
    if request.method == "POST" and path in _budgets:
        key = (request.client.host if request.client else "unknown", path)
        now = monotonic()
        start, count = _limits.pop(key, (now, 0))
        if now - start >= 60:
            start, count = now, 0
        _limits[key] = start, count + 1
        if len(_limits) > 10000:
            _limits.popitem(last=False)
        if count >= _budgets[path]:
            return JSONResponse({"detail":"Please retry later"}, status_code=429, headers={"Retry-After":"60"})
    if path == "/api/eval/token" and os.getenv("ENABLE_EVAL_TOKEN", "0" if os.getenv("APP_ENV") == "production" else "1") != "1":
        return JSONResponse({"detail":"Evaluation disabled"}, status_code=404)
    if request.method in {"POST","PUT","PATCH"} and request.headers.get("content-length","").isdigit() and int(request.headers["content-length"]) > (10_000_000 if path == "/api/stt" else 131072) and path.startswith("/api/"):
        return JSONResponse({"detail":"Request is too large."}, status_code=413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    if path.startswith("/assets/"):
        response.headers["Cache-Control"] = "public,max-age=86400"
    if path not in ("/docs", "/redoc", "/docs/oauth2-redirect"):
        response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"

    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    # Explicitly permit same-origin browser geolocation on localhost & HTTPS deployments
    if "permissions-policy" not in response.headers:
        response.headers["Permissions-Policy"] = "geolocation=(self)"
    path = request.url.path
    if path == "/" or path.endswith((".html", ".js", ".css")):
        response.headers["Cache-Control"] = "no-cache"
    return response


# Feature routers (order preserved from the original file).
app.include_router(catalogue.router)
app.include_router(auth.router)
app.include_router(addresses.router)
app.include_router(chat.router)
app.include_router(system.router)
app.include_router(cart.router)
app.include_router(orders.router)
app.include_router(groups.router)


@app.get("/api/mcp/tools")
async def mcp_tools_info():
    tools = await list_mcp_tools_metadata()
    return {"ok": True, "endpoint": "/mcp", "count": len(tools), "tools": tools}


# --- M1: Auth & Profiles ---


# --- M3: Eval Token Minting ---


# --- M2: Discovery (works logged-out with safe public view AND logged-in with profile enforcement) ---


# --- Cart ---


# --- Preview & Orders ---


# --- M4: Genie AI Agent (SSE streaming + JSON endpoints) ---


# --- Security Audit Summary ---


# --- Bonus: Group Ordering ---


# --- Mount Authenticated Streamable HTTP MCP Endpoint (zero 307 redirects on /mcp and /mcp/) ---

# Insert before SPA catch-all routes so GET/POST/DELETE /mcp always hit the MCP ASGI app
app.router.routes.insert(0, Route("/mcp/", endpoint=_mcp_asgi_app, methods=["GET", "POST", "DELETE", "OPTIONS"]))
app.router.routes.insert(0, Route("/mcp", endpoint=_mcp_asgi_app, methods=["GET", "POST", "DELETE", "OPTIONS"]))


# --- Static Frontend ---

if (FRONTEND_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIR / "assets")), name="assets")


@app.get("/styles.css")
def serve_css():
    return FileResponse(FRONTEND_DIR / "styles.css", media_type="text/css")


@app.get("/app.js")
def serve_js():
    return FileResponse(FRONTEND_DIR / "app.js", media_type="application/javascript")


@app.get("/")
def serve_index():
    return FileResponse(FRONTEND_DIR / "index.html", media_type="text/html")


@app.get("/{full_path:path}")
def spa_fallback(full_path: str):
    if full_path.startswith(("api/", "mcp")):
        raise HTTPException(status_code=404, detail="Endpoint not found.")
    candidate = FRONTEND_DIR / full_path
    if candidate.is_file() and candidate.resolve().is_relative_to(FRONTEND_DIR.resolve()):
        return FileResponse(candidate)
    return FileResponse(FRONTEND_DIR / "index.html", media_type="text/html")

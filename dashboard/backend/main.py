"""
NiftyQuant Dashboard — FastAPI Backend
Run: uvicorn main:app --reload --port 8000
"""

import os
import re
import json
import asyncio
import logging
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()  # Load .env file for KITE_API_KEY, KITE_API_SECRET, etc.

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter  # noqa: F401 — re-exported type for tooling
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from ws_manager import WSManager
from routers import overview, positions, signals, backtest, trades, kite, yahoo_finance, admin, access_requests, landing_stats, watchlist, holdings, hdfc, hdfc_market_data, execution, journey, research
from config import INITIAL_CAPITAL
from github_data import fetch_github_json
from database import init_db, SessionLocal
from auth import get_current_user_from_ws_ticket, COOKIE_NAME
from jose import jwt as jose_jwt, JWTError

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("niftyquant")


# ── Startup secret-presence check ─────────────────────
# Empty fallbacks on these env vars are catastrophic in production:
#  - JWT_SECRET=""  → any HS256 token signed with "" is accepted (auth bypass)
#  - ENCRYPTION_KEY="" → Fernet init crashes when decrypting Kite tokens
#  - DATABASE_URL=""  → app boots without a DB and fails at first query
#  - KITE_API_KEY/SECRET="" → Kite OAuth + market data silently 401
# We refuse to boot in production when any are missing. "Production" = any managed
# host: Render sets RENDER, Fly.io sets FLY_APP_NAME, or set IS_PRODUCTION=1 explicitly.
# In local dev (none set) we log warnings but allow boot.

# Mirrors auth.py.IS_PRODUCTION — keep the two in sync. Without this, a non-Render
# host (Fly.io) would boot in "dev" mode and silently skip required-secret enforcement
# (ephemeral JWT_SECRET = forgeable tokens) + secure-cookie flags.
_IS_PRODUCTION = bool(
    os.getenv("IS_PRODUCTION") or os.getenv("RENDER") or os.getenv("FLY_APP_NAME")
)

_REQUIRED_SECRETS = (
    "JWT_SECRET",
    "ENCRYPTION_KEY",
    "DATABASE_URL",
    "KITE_API_KEY",
    "KITE_API_SECRET",
)


def _assert_required_secrets() -> None:
    missing = [name for name in _REQUIRED_SECRETS if not os.getenv(name)]
    if not missing:
        return
    msg = f"Missing required environment variables: {', '.join(missing)}"
    if _IS_PRODUCTION:
        raise RuntimeError(
            f"{msg}. Refusing to start in production. "
            "Set these in the host's secrets (Fly.io: `fly secrets set ...`) before deploying."
        )
    logger.warning("%s. Allowed in dev (RENDER unset) — DO NOT deploy without these.", msg)


_assert_required_secrets()


# GITHUB_TOKEN is the de-facto datasource on the managed host: results/ is NOT
# baked into the Fly image (see deploy/.dockerignore), so github_data.py reads
# results/*.json from the repo via the GitHub Contents API. It is not a security
# secret (so we don't refuse to boot), but an unset OR INVALID token means every
# signals / positions / trades / equity endpoint silently falls back to empty —
# a "green" deploy that serves no data. Warn loudly so the failure mode is visible.
if not os.getenv("GITHUB_TOKEN"):
    logger.warning(
        "GITHUB_TOKEN unset — results/ data is served from the repo via the GitHub "
        "Contents API; without a valid token the dashboard returns EMPTY "
        "signals/positions/trades/equity. Set it in the host secrets."
    )


from ratelimit import limiter  # keyed on the real client IP behind Fly (netutil.client_ip)
# Interactive API docs are a map of every endpoint for an attacker; serve them only in dev.
app = FastAPI(
    title="NiftyQuant Dashboard", version="2.0.0",
    docs_url=None if _IS_PRODUCTION else "/docs",
    redoc_url=None if _IS_PRODUCTION else "/redoc",
    openapi_url=None if _IS_PRODUCTION else "/openapi.json",
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, lambda req, exc: JSONResponse(
    status_code=429, content={"detail": "Too many requests. Please slow down."}
))
# SECURITY: SlowAPIMiddleware must be registered for the limiter's default_limits
# (60/min per IP) to actually apply. Without it the limiter is inert and auth
# endpoints (/auth/login, /auth/refresh) have NO brute-force protection despite
# the documented 60/min policy. NOTE: this turns on global 60/min/IP throttling —
# monitor for 429s on data-dense dashboard pages after deploy.
app.add_middleware(SlowAPIMiddleware)

# ── Initialize database on startup ────────────────────
@app.on_event("startup")
def startup():
    init_db()
    logger.info("Database tables initialized")


# ── CORS — restricted to known origins ────────────────

ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://localhost:5174",
    "http://localhost:5175",
    "http://localhost:3000",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:5174",
    "https://nifty-satvik.vercel.app",
]
extra_origin = os.environ.get("ALLOWED_ORIGIN", "")
if extra_origin:
    ALLOWED_ORIGINS.extend([o.strip() for o in extra_origin.split(",") if o.strip()])

# Allow THIS project's Vercel preview/branch deployments only. Tightened from an open
# `*.vercel.app` wildcard (r"https://([a-z0-9-]+\.)*vercel\.app"), which permitted ANY Vercel
# site — including an attacker-deployed one — as a browser origin. Preview URLs carry both the
# `nifty-satvik` project prefix AND the `kreeshpatels-projects` team slug; an attacker cannot
# create a project under someone else's team scope, so the slug is the un-forgeable anchor.
# Production `nifty-satvik.vercel.app` is in ALLOWED_ORIGINS above; any custom domain or bare-format
# preview URL is added at deploy time via the ALLOWED_ORIGIN env var (handled above).
# Matches e.g.: nifty-satvik-git-main-kreeshpatels-projects.vercel.app,
#               nifty-satvik-abc123-kreeshpatels-projects.vercel.app
ALLOWED_ORIGIN_REGEX = r"https://nifty-satvik-[a-z0-9-]+-kreeshpatels-projects\.vercel\.app$"

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_origin_regex=ALLOWED_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
    # Explicit allowlist (was "*"). Frontend only ever sends Content-Type
    # (JSON requests) — Authorization and X-Requested-With are kept as
    # defensive defaults for any future helper that adds them.
    # X-Service-Token is server-to-server (cron), bypasses CORS preflight,
    # so it is NOT listed here intentionally.
    allow_headers=["Content-Type", "Authorization", "X-Requested-With"],
)


# ── Security Headers Middleware ───────────────────────

# CSP for backend-served HTML (/terminal static page; /docs in dev only). The SPA is hosted
# on Vercel — its CSP lives in frontend/vercel.json. ENFORCED in production: no inline
# script anywhere, so an injected <script> cannot run. Dev keeps 'unsafe-inline' because
# FastAPI's /docs page is built from inline scripts and is only served in dev.
_CSP = (
    "default-src 'self'; "
    + ("script-src 'self'; " if _IS_PRODUCTION else "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; ")
    + "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdn.jsdelivr.net; "
    "font-src 'self' https://fonts.gstatic.com data:; "
    "img-src 'self' data: https:; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "object-src 'none'"
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    h = response.headers
    h["X-Content-Type-Options"] = "nosniff"
    h["X-Frame-Options"] = "DENY"
    # X-XSS-Protection is deprecated and can introduce XSS in old engines; "0" is the
    # OWASP-recommended value now that CSP does the job.
    h["X-XSS-Protection"] = "0"
    h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    h["Referrer-Policy"] = "strict-origin-when-cross-origin"
    h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
    h["Cross-Origin-Opener-Policy"] = "same-origin"
    h["Content-Security-Policy"] = _CSP
    # Authenticated JSON must never sit in a shared cache.
    if request.url.path.startswith("/api/") and "cache-control" not in h:
        h["Cache-Control"] = "no-store"
    return response


# ── JWT Auth Middleware — protect all /api/* routes ───

PUBLIC_PATHS = {
    "/", "/health", "/api/health", "/docs", "/openapi.json", "/redoc",
    "/api/auth/login", "/api/auth/login/mfa", "/api/auth/refresh",
    "/api/auth/forgot-password", "/api/auth/reset-password",
    # Landing page endpoints (safe — no actionable trading data)
    "/api/access-requests",
    "/api/yahoo/index-sparklines",
    "/api/landing-stats",
    # Cron prune-exemption — protected by X-Service-Token at the endpoint,
    # not by user JWT. Rejecting at the middleware would short-circuit the
    # service-token check, so we let it through here and enforce in the
    # router.
    "/api/positions/nq/signal-ids",
}

JWT_SECRET = os.getenv("JWT_SECRET", "")
JWT_ALGORITHM = "HS256"


_ORIGIN_REGEX = re.compile(ALLOWED_ORIGIN_REGEX)


def _cors_headers(request: Request) -> dict:
    """Build CORS headers manually for short-circuited responses."""
    origin = request.headers.get("origin", "")
    if origin and (origin in ALLOWED_ORIGINS or _ORIGIN_REGEX.fullmatch(origin)):
        return {
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Credentials": "true",
            "Vary": "Origin",
        }
    return {}


def _middleware_extract_token(request: Request) -> str | None:
    """
    Pull the session JWT for the auth middleware. Bearer token first,
    legacy cookie fallback during the migration compat window. Mirrors
    auth.py::_extract_bearer_token + auth.py::get_current_user precedence.
    """
    auth_header = request.headers.get("Authorization", "") or request.headers.get("authorization", "")
    if auth_header:
        scheme, _, raw_token = auth_header.partition(" ")
        if scheme.lower() == "bearer" and raw_token.strip():
            return raw_token.strip()
    # Legacy cookie fallback — remove after 2026-06-02
    return request.cookies.get(COOKIE_NAME)


@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    path = request.url.path

    # Allow public paths and OPTIONS (CORS preflight)
    if path in PUBLIC_PATHS or request.method == "OPTIONS" or not path.startswith("/api"):
        return await call_next(request)

    # Accept Authorization: Bearer header OR legacy nq_access cookie.
    # auth.py::get_current_user does the same precedence — the middleware
    # is here only as a fast-path 401 for unauthenticated requests, not as
    # the authoritative auth check (that's the dependency in each route).
    token = _middleware_extract_token(request)
    if not token:
        return JSONResponse(
            status_code=401,
            content={"detail": "Not authenticated"},
            headers=_cors_headers(request),
        )

    try:
        jose_jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except JWTError:
        return JSONResponse(
            status_code=401,
            content={"detail": "Invalid session"},
            headers=_cors_headers(request),
        )

    return await call_next(request)


# ── Routers ───────────────────────────────────────────

from auth import router as auth_router
app.include_router(auth_router, prefix="/api")
app.include_router(overview.router, prefix="/api")
app.include_router(positions.router, prefix="/api")
app.include_router(signals.router, prefix="/api")
app.include_router(backtest.router, prefix="/api")
app.include_router(trades.router, prefix="/api")
app.include_router(kite.router, prefix="/api")
app.include_router(yahoo_finance.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
app.include_router(access_requests.router, prefix="/api")
app.include_router(landing_stats.router, prefix="/api")
app.include_router(watchlist.router, prefix="/api")
app.include_router(holdings.router, prefix="/api")
app.include_router(execution.router, prefix="/api")
app.include_router(journey.router, prefix="/api")
app.include_router(research.router, prefix="/api")
app.include_router(hdfc.router, prefix="/api")
app.include_router(hdfc_market_data.router, prefix="/api")

ws_manager = WSManager()


def build_live_payload(is_admin: bool = False) -> dict:
    """Build the /ws periodic-update payload.

    Multi-user semantics (Sprint 1): paper portfolio is admin-only.
    Non-admin sockets get zeroed portfolio (they should use /kite/*
    endpoints for per-user brokerage state). Regime + timestamp are
    the same for everyone (market-wide signals).
    """
    portfolio = {"total_value": 0, "cash": 0,
                 "invested": 0, "total_return_pct": 0,
                 "drawdown_pct": 0, "n_positions": 0, "source": "none"}
    regime = {"regime": "UNKNOWN", "confidence": 0, "vix": 0, "breadth": 0, "nifty_rsi": 0}

    if is_admin:
        portfolio = {"total_value": INITIAL_CAPITAL, "cash": INITIAL_CAPITAL,
                     "invested": 0, "total_return_pct": 0,
                     "drawdown_pct": 0, "n_positions": 0, "source": "paper"}
        try:
            state = fetch_github_json("results/paper_portfolio_weekly.json")
            if state:
                pos = state.get("positions", {})
                invested = sum(p.get("current_value", 0) for p in pos.values())
                total = state.get("cash", INITIAL_CAPITAL) + invested
                peak = state.get("peak_value", total)
                portfolio = {
                    "total_value": round(total, 2),
                    "cash": round(state.get("cash", INITIAL_CAPITAL), 2),
                    "invested": round(invested, 2),
                    "total_return_pct": round((total / INITIAL_CAPITAL - 1) * 100, 2),
                    "drawdown_pct": round((total - peak) / max(peak, 1) * 100, 2),
                    "n_positions": len(pos),
                    "source": "paper",
                }
        except Exception:
            pass

    return {
        "type": "update",
        "timestamp": datetime.now().isoformat(),
        "portfolio": portfolio,
        "regime": regime,
    }


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    """
    WebSocket endpoint for live data streaming.
    Requires a valid WS ticket (short-lived JWT) as query param.
    """
    # Authenticate via ticket
    ticket = ws.query_params.get("ticket")
    if not ticket:
        await ws.close(code=4001, reason="Missing authentication ticket")
        return

    def _check_ticket():
        # Sync DB work, kept off the event loop (2026-11-05 outage: a blocked DB call froze the whole app).
        db = SessionLocal()
        try:
            return get_current_user_from_ws_ticket(ticket, db)
        finally:
            db.close()

    user = await asyncio.to_thread(_check_ticket)

    if not user:
        await ws.close(code=4001, reason="Invalid or expired ticket")
        return

    # Capture is_admin at connect time so periodic task doesn't hold
    # the DB session; role changes during a socket's lifetime are not
    # observed (acceptable — ticket TTL is short, reconnect picks up
    # the new role).
    is_admin = bool(getattr(user, "is_admin", False))

    await ws_manager.connect(ws)
    try:
        # Start periodic portfolio update task
        async def periodic_updates():
            while True:
                try:
                    data = build_live_payload(is_admin=is_admin)
                    await ws_manager.send_to(ws, json.dumps(data))
                except Exception:
                    break
                await asyncio.sleep(10)

        update_task = asyncio.create_task(periodic_updates())

        # Listen for client messages (subscribe/unsubscribe)
        while True:
            raw = await ws.receive_text()
            await ws_manager.handle_client_message(ws, raw)

    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.debug(f"WebSocket error: {e}")
    finally:
        update_task.cancel()
        ws_manager.disconnect(ws)


@app.get("/")
def root():
    return {"status": "NiftyQuant API running", "version": "2.0.0", "docs": "/docs"}


@app.api_route("/health", methods=["GET", "HEAD"])
def health_root():
    return {"status": "ok", "timestamp": datetime.now().isoformat()}


@app.api_route("/api/health", methods=["GET", "HEAD"])
def health():
    return {"status": "ok", "timestamp": datetime.now().isoformat()}


# ── Parallel terminal frontend (frontend2/) served SAME-ORIGIN at /terminal ──────────────────────
# Serving it from the API origin means the nq_access cookie and /api calls work with zero CORS, and
# frontend2's LIVE/SAMPLE badge flips to LIVE. frontend2/ is baked into the image by `COPY . .`
# (it is NOT in .dockerignore, unlike `frontend`/`dashboard/frontend`). Registered LAST so it can
# never shadow an /api route, and guarded so a missing directory never breaks API startup. The
# explicit /terminal -> /terminal/ redirect makes the page's relative asset paths resolve.
from pathlib import Path as _TermPath
from fastapi.responses import RedirectResponse as _TermRedirect
from fastapi.staticfiles import StaticFiles as _TermStatic

_FRONTEND2_DIR = _TermPath(__file__).resolve().parents[2] / "frontend2"
if (_FRONTEND2_DIR / "index.html").is_file():
    @app.get("/terminal", include_in_schema=False)
    def _terminal_index_redirect():
        return _TermRedirect(url="/terminal/")

    app.mount("/terminal", _TermStatic(directory=str(_FRONTEND2_DIR), html=True), name="terminal")
    logger.info("Parallel terminal frontend mounted at /terminal (%s)", _FRONTEND2_DIR)
else:
    logger.warning("frontend2/ not found at %s — /terminal not mounted", _FRONTEND2_DIR)

"""Production hardening: rate limiting, CORS origins, and security headers.

Configuration (all environment variables; every default is safe for local dev):

  ENV                  "production" turns on the strict checks (auth.py refuses
                       to start without JWT_SECRET; "*" is refused as a CORS
                       origin). Anything else is treated as development.
  ALLOWED_ORIGINS      Comma-separated browser origins allowed to call the API
                       from another site, e.g. "https://app.example.com".
                       Default: localhost only. The bundled frontend is served
                       by this same app (same origin), so it needs no entry.
  LOGIN_RATE_LIMIT     Max POST /auth/login per client IP. Default "10/minute".
  SIGNUP_RATE_LIMIT    Max POST /auth/signup per client IP. Default "10/minute".
  TRUSTED_PROXY_HOPS   How many reverse proxies sit in front of the app (see
                       client_ip). Default 0 = none, use the socket address.
"""
import os

from fastapi import Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from starlette.middleware.base import BaseHTTPMiddleware

DEFAULT_ALLOWED_ORIGINS = "http://localhost:8000,http://127.0.0.1:8000"
LOGIN_RATE_LIMIT = os.environ.get("LOGIN_RATE_LIMIT", "10/minute")
SIGNUP_RATE_LIMIT = os.environ.get("SIGNUP_RATE_LIMIT", "10/minute")


def is_production(environ=os.environ) -> bool:
    return environ.get("ENV", "").strip().lower() == "production"


# ---------- CORS ----------

def allowed_origins(environ=os.environ) -> list[str]:
    """Parse ALLOWED_ORIGINS (comma-separated). Unset -> localhost dev origins.
    A wildcard is refused in production: it would let any website call the API
    from a visitor's browser."""
    raw = environ.get("ALLOWED_ORIGINS")
    if raw is None:
        raw = DEFAULT_ALLOWED_ORIGINS
    origins = [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
    if "*" in origins and is_production(environ):
        raise RuntimeError(
            "ALLOWED_ORIGINS must not contain '*' when ENV=production. "
            "List the exact origins instead, e.g. ALLOWED_ORIGINS=https://app.example.com"
        )
    return origins


# ---------- Security headers ----------

class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Adds baseline hardening headers to every response (API, static files, errors)."""

    HEADERS = {
        "X-Content-Type-Options": "nosniff",  # browsers must not guess a file's type
        "X-Frame-Options": "DENY",            # the app can't be embedded in another site's frame
    }

    async def dispatch(self, request, call_next):
        response = await call_next(request)
        for name, value in self.HEADERS.items():
            response.headers.setdefault(name, value)
        return response


# ---------- Rate limiting ----------

def client_ip(request: Request) -> str:
    """The IP to rate-limit by.

    By default this is the socket peer. Behind a reverse proxy (Render, nginx)
    every request would then appear to come from the proxy and share one
    bucket, so set TRUSTED_PROXY_HOPS to the number of proxies in front of the
    app: the real client is then the Nth-from-last entry of X-Forwarded-For,
    which is the part appended by YOUR proxies. The first entries are whatever
    the client chose to send and are never trusted. If the header has fewer
    entries than hops, fall back to the socket peer.
    """
    peer = request.client.host if request.client else "unknown"
    try:
        hops = int(os.environ.get("TRUSTED_PROXY_HOPS", "0"))
    except ValueError:
        hops = 0
    if hops > 0:
        parts = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        if len(parts) >= hops:
            return parts[-hops]
    return peer


# In-memory counters: per process, reset on restart. Fine for one web worker;
# with several workers/instances each counts separately (use a Redis storage
# URI on the Limiter if you scale out).
limiter = Limiter(key_func=client_ip)


def rate_limit_handler(request: Request, exc) -> JSONResponse:
    # {"detail": ...} matches every other error, so the frontend shows it as-is.
    return JSONResponse(
        {"detail": "Too many attempts from this address. Please wait a minute and try again."},
        status_code=429,
        headers={"Retry-After": "60"},
    )

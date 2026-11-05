"""Operational visibility: structured request logs and safe error handling.

Everything goes to stdout as one JSON object per line, which Render (and most
hosts) capture automatically -- no external logging service needed. Example:

  {"ts": "...", "level": "INFO", "event": "request", "request_id": "3f9c1a2b7d40",
   "method": "GET", "path": "/me/progress/1", "status": 200, "duration_ms": 12.4, "user_id": 2}

What is deliberately NOT logged: query strings (search terms can be names or
emails), request bodies (passwords), and the Authorization header (tokens).

Unhandled exceptions never reach the client as a stack trace. The client gets
a generic 500 plus a short reference id; the full traceback is logged once,
server-side, with the same id, so "reference 3f9c1a2b7d40" in a bug report
points straight at the right log entry.

Configuration: LOG_LEVEL (default INFO; DEBUG also shows /health checks).
"""
import json
import logging
import os
import sys
import time
import uuid
from datetime import datetime, timezone

from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

request_log = logging.getLogger("gobez.request")
error_log = logging.getLogger("gobez.error")


class _StdoutHandler(logging.StreamHandler):
    """Writes to whatever sys.stdout is *at emit time*. A plain
    StreamHandler(sys.stdout) would keep a stale reference if stdout is later
    swapped (e.g. by pytest's output capture) and crash on a closed stream."""

    def __init__(self):
        super().__init__(sys.stdout)

    @property
    def stream(self):
        return sys.stdout

    @stream.setter
    def stream(self, value):
        pass


def configure_logging() -> None:
    """Idempotent: safe to call on every import/reload."""
    logger = logging.getLogger("gobez")
    logger.setLevel(getattr(logging, os.environ.get("LOG_LEVEL", "INFO").upper(), logging.INFO))
    if not any(isinstance(h, _StdoutHandler) for h in logger.handlers):
        handler = _StdoutHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))  # the message is already JSON
        logger.addHandler(handler)


def log_event(logger: logging.Logger, level: int, event: str, exc_info=False, **fields) -> None:
    payload = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "level": logging.getLevelName(level),
        "event": event,
        **fields,
    }
    logger.log(level, json.dumps(payload, default=str), exc_info=exc_info)


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """One log line per request, plus the catch-all for unhandled exceptions.

    Catching exceptions here (rather than leaving them to Starlette's outermost
    handler) means the traceback is logged exactly once, the request still gets
    its log line with status 500, and the 500 response still passes through the
    security-header and CORS middleware that wrap this one.
    """

    async def dispatch(self, request, call_next):
        request_id = uuid.uuid4().hex[:12]
        request.state.request_id = request_id
        request.state.user_id = None  # auth.get_current_user fills this in for logged-in callers
        path = request.url.path  # no query string, on purpose
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception as exc:
            log_event(
                error_log, logging.ERROR, "unhandled_exception", exc_info=True,
                request_id=request_id, method=request.method, path=path,
                user_id=request.state.user_id, error_type=type(exc).__name__,
            )
            response = JSONResponse(
                {"detail": f"Internal server error (reference {request_id}).", "request_id": request_id},
                status_code=500,
            )
        duration_ms = round((time.perf_counter() - started) * 1000, 1)
        response.headers["X-Request-ID"] = request_id

        if path == "/health":
            level = logging.DEBUG  # load balancers poll this every few seconds; keep it out of the log
        elif response.status_code >= 500:
            level = logging.ERROR
        else:
            level = logging.INFO
        log_event(
            request_log, level, "request",
            request_id=request_id, method=request.method, path=path,
            status=response.status_code, duration_ms=duration_ms, user_id=request.state.user_id,
        )
        return response

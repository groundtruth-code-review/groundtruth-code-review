"""The ingest API: `POST /reviews`, `GET /stats`, `GET /recommendations`, and
`GET /healthz`. See the module docstring in `__init__.py` for what this is.

Run it with `uvicorn groundtruth_review.server.app:app`. `GROUNDTRUTH_DB_URL` (or
`DATABASE_URL`) has to be set before it will start; there is no default,
on purpose (see `db.dsn_from_env`). `GROUNDTRUTH_INGEST_TOKEN` must also be set
in production (fail-closed) unless `GROUNDTRUTH_ALLOW_UNAUTHENTICATED=1`.
"""

from __future__ import annotations

import hmac
import json
import logging
import os
import time
from collections.abc import Iterable
from contextlib import asynccontextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from . import db
from .models import IngestRequest

logger = logging.getLogger(__name__)

ENV_TOKEN = "GROUNDTRUTH_INGEST_TOKEN"
ENV_ALLOW_UNAUTHENTICATED = "GROUNDTRUTH_ALLOW_UNAUTHENTICATED"
ENV_MAX_BODY_BYTES = "GROUNDTRUTH_MAX_BODY_BYTES"
DEFAULT_MAX_BODY_BYTES = 5_242_880  # 5 MiB

_TRUTHY_VALUES = frozenset({"1", "true", "yes"})

_request_log_extra: ContextVar[dict[str, Any] | None] = ContextVar("_request_log_extra", default=None)


def _allow_unauthenticated() -> bool:
    val = (os.environ.get(ENV_ALLOW_UNAUTHENTICATED) or "").strip().lower()
    return val in _TRUTHY_VALUES


def _max_body_bytes() -> int:
    raw = os.environ.get(ENV_MAX_BODY_BYTES)
    if raw is None or not raw.strip():
        return DEFAULT_MAX_BODY_BYTES
    val = int(raw)
    if val <= 0:
        raise ValueError(f"{ENV_MAX_BODY_BYTES} must be > 0, got {val}")
    return val


class _InvalidContentLengthError(ValueError):
    pass


class _PayloadTooLargeError(HTTPException):
    def __init__(self, max_bytes: int) -> None:
        super().__init__(
            status_code=413,
            detail=f"Request body exceeds maximum allowed size of {max_bytes} bytes",
        )


def _parse_content_length(headers: Iterable[tuple[bytes, bytes]]) -> int | None:
    for name, value in headers:
        if name.lower() == b"content-length":
            try:
                length = int(value.decode("ascii").strip())
            except (UnicodeDecodeError, ValueError) as exc:
                raise _InvalidContentLengthError("invalid Content-Length header") from exc
            if length < 0:
                raise _InvalidContentLengthError("invalid Content-Length header")
            return length
    return None


class RequestHardeningMiddleware:
    """ASGI middleware enforcing a request body byte limit and emitting one
    structured JSON access log line per HTTP request without logging secrets.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start = time.perf_counter()
        status_code = 500
        response_started = False
        extra: dict[str, Any] = {}
        ctx_token = _request_log_extra.set(extra)

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                status_code = message["status"]
                response_started = True
            await send(message)

        try:
            max_bytes = _max_body_bytes()
            try:
                content_length = _parse_content_length(scope.get("headers", ()))
            except _InvalidContentLengthError as exc:
                resp = JSONResponse({"detail": str(exc)}, status_code=status.HTTP_400_BAD_REQUEST)
                await resp(scope, receive, send_wrapper)
                return

            if content_length is not None and content_length > max_bytes:
                resp = JSONResponse(
                    {"detail": f"Request body exceeds maximum allowed size of {max_bytes} bytes"},
                    status_code=413,
                )
                await resp(scope, receive, send_wrapper)
                return

            bytes_received = 0

            async def limited_receive() -> Message:
                nonlocal bytes_received
                message = await receive()
                if message["type"] == "http.request":
                    bytes_received += len(message.get("body", b""))
                    if bytes_received > max_bytes:
                        raise _PayloadTooLargeError(max_bytes)
                return message

            try:
                await self.app(scope, limited_receive, send_wrapper)
            except _PayloadTooLargeError as exc:
                if response_started:
                    raise
                resp = JSONResponse({"detail": exc.detail}, status_code=413)
                await resp(scope, receive, send_wrapper)
        finally:
            _request_log_extra.reset(ctx_token)
            entry: dict[str, Any] = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "method": scope.get("method", ""),
                "path": scope.get("path", ""),
                "status": status_code,
                "duration_ms": round((time.perf_counter() - start) * 1000, 3),
            }
            if extra:
                entry.update(extra)
            logger.info(json.dumps(entry, separators=(",", ":")))


def _log_auth_startup_state() -> None:
    if not os.environ.get(ENV_TOKEN):
        if _allow_unauthenticated():
            logger.warning(
                "SECURITY WARNING: %s is enabled and %s is unset; "
                "authenticated endpoints are running WITHOUT authentication!",
                ENV_ALLOW_UNAUTHENTICATED,
                ENV_TOKEN,
            )
        else:
            logger.warning(
                "%s is not configured; authenticated endpoints will fail closed with 503",
                ENV_TOKEN,
            )


@asynccontextmanager
async def lifespan(app: FastAPI):
    _log_auth_startup_state()
    db.init_pool()
    try:
        with db.get_conn() as conn:
            db.init_db(conn)
        yield
    finally:
        db.close_pool()


app = FastAPI(
    title="groundtruth-review ingest",
    description="Optional, self-hosted: stores what `groundtruth review` already "
    "printed. See docs/server-mode-design.md.",
    lifespan=lifespan,
)
app.add_middleware(RequestHardeningMiddleware)


def require_token(authorization: str | None = Header(default=None)) -> None:
    """Fail-closed bearer authentication.

    If `GROUNDTRUTH_INGEST_TOKEN` is unset, requests are rejected with HTTP 503
    unless `GROUNDTRUTH_ALLOW_UNAUTHENTICATED` is explicitly set to a truthy
    value (`1`, `true`, `yes`).
    """
    expected = os.environ.get(ENV_TOKEN)
    if not expected:
        if _allow_unauthenticated():
            return
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            f"{ENV_TOKEN} is not configured",
        )
    got = (authorization or "").removeprefix("Bearer ").strip()
    # constant-time: a bearer token is a secret, and a plain `!=` leaks how
    # many leading characters matched through response timing
    if not got or not hmac.compare_digest(got, expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or missing token")


@app.get("/healthz")
def healthz() -> dict:
    """Verifies the database, not just that the process is up -- a health
    check that only proves it can answer HTTP is proving the least
    interesting thing about this service.
    """
    try:
        with db.get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
    except Exception as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"database unreachable: {exc}") from exc
    return {"status": "ok"}


@app.post("/reviews", dependencies=[Depends(require_token)])
def ingest(req: IngestRequest) -> dict:
    extra = _request_log_extra.get()
    if extra is not None:
        extra["repo"] = req.repo
    with db.get_conn() as conn:
        ingested = db.ingest_review(conn, req)
    if extra is not None:
        extra["review_id"] = ingested.review_id
    return {"status": "ok", "id": ingested.review_id, "feedback_recorded": ingested.feedback_recorded}


@app.get("/stats", dependencies=[Depends(require_token)])
def stats(repo: str = Query(min_length=1), days: int = Query(default=30, ge=1, le=3650)) -> dict:
    """Per-category counts of what was posted and how people reacted to it, for
    one repository. The numbers the other half of this server exists to collect.
    """
    with db.get_conn() as conn:
        return db.repo_stats(conn, repo, days)


@app.get("/recommendations", dependencies=[Depends(require_token)])
def recommendations(
    repo: str = Query(min_length=1),
    days: int = Query(default=30, ge=1, le=3650),
    min_samples: int = Query(default=10, ge=1, le=10000),
    high_fp_threshold: float = Query(default=0.4, gt=0.0, le=1.0),
) -> dict:
    """Read-only tuning recommendations derived from stored feedback rates."""
    with db.get_conn() as conn:
        return db.repo_recommendations(
            conn,
            repo,
            days=days,
            min_samples=min_samples,
            high_fp_threshold=high_fp_threshold,
        )

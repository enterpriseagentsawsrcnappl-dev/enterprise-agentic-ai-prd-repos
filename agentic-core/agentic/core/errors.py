"""Stable error envelope: {code, message, trace_id, details}.

Every error returned by the API uses this shape (docs/architecture/api-conventions.md).
Internal exception text is logged, never returned to the client.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from agentic.core.observability.context import current_trace_id
from agentic.core.observability.logging import get_logger

log = get_logger(__name__)


class AppError(Exception):
    """Expected, client-facing error with a stable machine-readable code."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


def envelope(code: str, message: str, details: Any = None) -> dict[str, Any]:
    return {
        "code": code,
        "message": message,
        "trace_id": current_trace_id(),
        "details": details,
    }


def _json(status_code: int, content: dict[str, Any]) -> JSONResponse:
    """JSON error response that always carries X-Trace-Id.

    Handlers for unhandled exceptions run outside user middleware (Starlette's
    ServerErrorMiddleware), so the header is set here rather than in middleware.
    """
    return JSONResponse(status_code=status_code, content=content, headers={"X-Trace-Id": current_trace_id()})


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return _json(exc.status_code, envelope(exc.code, exc.message, exc.details))

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        details = [{"loc": list(e.get("loc", [])), "msg": e.get("msg"), "type": e.get("type")} for e in exc.errors()]
        return _json(422, envelope("VALIDATION_ERROR", "Request validation failed", details))

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {
            401: "UNAUTHENTICATED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            405: "METHOD_NOT_ALLOWED",
        }.get(exc.status_code, "HTTP_ERROR")
        return _json(exc.status_code, envelope(code, str(exc.detail)))

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error: %s", type(exc).__name__)
        return _json(500, envelope("INTERNAL_ERROR", "An internal error occurred. Use trace_id to correlate."))

"""FastAPI dependencies: authentication, permission gates, tenant rate limits and idempotency."""

from __future__ import annotations

from typing import Callable

from fastapi import Depends, Header, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from agentic.platform.container import Container
from agentic.core.errors import AppError
from agentic.core.observability.context import set_actor, set_tenant
from agentic.identity.auth import Principal, TokenError, verify_token

_container: Container | None = None
_bearer = HTTPBearer(auto_error=False, description="JWT issued by POST /v1/auth/login")


def set_container(container: Container | None) -> None:
    global _container
    _container = container


def get_container() -> Container:
    if _container is None:
        raise RuntimeError("service container has not been initialised")
    return _container


def current_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> Principal:
    if credentials is None:
        raise AppError(401, "UNAUTHENTICATED", "A bearer token is required")
    container = get_container()
    try:
        principal = verify_token(container.settings, credentials.credentials)
    except TokenError as exc:
        raise AppError(401, "TOKEN_INVALID", "The bearer token is not valid or has expired") from exc
    tenant = container.db.fetch_one("SELECT status FROM tenants WHERE id = %s", (principal.tenant_id,))
    if tenant is None or tenant["status"] != "active":
        raise AppError(403, "TENANT_INACTIVE", "The tenant is suspended or does not exist")
    set_tenant(principal.tenant_id)
    set_actor(principal.user_id)
    return principal


def require(permission: str) -> Callable[..., Principal]:
    def dependency(principal: Principal = Depends(current_principal)) -> Principal:
        if not principal.has(permission):
            raise AppError(403, "FORBIDDEN", "Your role does not allow this action",
                           {"required_permission": permission})
        return principal

    return dependency


def enforce_rate_limit(request: Request, response: Response, principal: Principal = Depends(current_principal)) -> None:
    container = get_container()
    row = container.db.fetch_one("SELECT requests_per_minute FROM tenant_settings WHERE tenant_id = %s",
                                 (principal.tenant_id,))
    limit = int(row["requests_per_minute"]) if row else container.settings.rate_limit_per_minute_default
    allowed, remaining = container.limiter.hit(f"tenant:{principal.tenant_id}", limit)
    response.headers["X-RateLimit-Limit"] = str(limit)
    response.headers["X-RateLimit-Remaining"] = str(remaining)
    if not allowed:
        raise AppError(429, "RATE_LIMITED", "Tenant request rate limit exceeded", {"limit_per_minute": limit})


def idempotency_key(idempotency_key_header: str | None = Header(default=None, alias="Idempotency-Key")) -> str:
    if not idempotency_key_header or not (8 <= len(idempotency_key_header) <= 128):
        raise AppError(400, "IDEMPOTENCY_KEY_REQUIRED",
                       "The Idempotency-Key header is required (8-128 characters)")
    return idempotency_key_header

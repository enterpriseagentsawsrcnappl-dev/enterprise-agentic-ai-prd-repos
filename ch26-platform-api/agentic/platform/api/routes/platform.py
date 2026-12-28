"""Health, build metadata, identity and reference applications."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from agentic.platform.api.deps import current_principal, get_container
from agentic.platform.api.schemas import (
    BuildInfo,
    ErrorEnvelope,
    HealthStatus,
    LoginRequest,
    LoginResponse,
    ReadyStatus,
    ReferenceApp,
    UserOut,
)
from agentic.core.errors import AppError
from agentic.identity.auth import issue_token, verify_password
from agentic.identity.rbac import permissions_for

health_router = APIRouter(tags=["Health"])
meta_router = APIRouter(prefix="/v1/meta", tags=["Health"])
auth_router = APIRouter(prefix="/v1/auth", tags=["Identity"])
reference_router = APIRouter(prefix="/v1/reference-apps", tags=["Reference applications"])

from agentic.reference.catalog import REFERENCE_APPS


@health_router.get("/health/live", response_model=HealthStatus, summary="Liveness probe")
def live() -> HealthStatus:
    return HealthStatus(status="ok")


@health_router.get("/health/ready", response_model=ReadyStatus, summary="Readiness probe",
                   description="Checks PostgreSQL, Redis and OPA. Returns degraded (not failed) when an optional dependency is down.")
def ready() -> ReadyStatus:
    c = get_container()
    checks: dict[str, str] = {}
    try:
        c.db.ping()
        checks["postgres"] = "ok"
    except Exception:  # noqa: BLE001
        checks["postgres"] = "unavailable"
    checks["redis"] = "ok" if c.limiter.ping() else "unavailable"
    opa_ok = getattr(c.pdp, "health", lambda: False)()
    checks["opa"] = "ok" if opa_ok else "unavailable"
    checks["llm_provider"] = c.settings.llm_provider
    checks["embedding_provider"] = c.settings.embedding_provider
    degraded = any(checks[k] == "unavailable" for k in ("postgres", "redis", "opa"))
    return ReadyStatus(status="degraded" if degraded else "ok", checks=checks)


@meta_router.get("/build", response_model=BuildInfo, summary="Build and provider information",
                 description="Non-sensitive: which model and embedding providers are active. Used by the UI footer.")
def build() -> BuildInfo:
    c = get_container()
    return BuildInfo(
        version=c.settings.app_version,
        environment=c.settings.environment,
        embedding_provider=c.settings.embedding_provider,
        llm_provider=c.settings.llm_provider,
        auth_mode="local-jwt-hs256 (OIDC-compatible claims)",
    )


@auth_router.post(
    "/login",
    response_model=LoginResponse,
    summary="Exchange credentials for a bearer token",
    description="Returns an HS256 JWT with issuer, audience, subject, tenant and role claims. Failed attempts are audited.",
    responses={401: {"model": ErrorEnvelope, "description": "Invalid credentials"}},
)
def login(body: LoginRequest) -> LoginResponse:
    c = get_container()
    user = c.db.fetch_one(
        """SELECT u.id, u.username, u.display_name, u.password_hash, u.roles, u.tenant_id, t.slug AS tenant_slug
           FROM users u JOIN tenants t ON t.id = u.tenant_id WHERE u.username = %s""",
        (body.username,),
    )
    if user is None or not verify_password(body.password, user["password_hash"]):
        c.audit.record(tenant_id=None, actor_id=body.username, action="auth.failed", resource_type="user",
                       resource_id=body.username, trace_id=None, event={"reason": "invalid_credentials"})
        raise AppError(401, "INVALID_CREDENTIALS", "Username or password is incorrect")
    roles = list(user["roles"])
    token, ttl = issue_token(c.settings, user_id=str(user["id"]), tenant_id=str(user["tenant_id"]),
                             tenant_slug=user["tenant_slug"], roles=roles)
    c.audit.record(tenant_id=str(user["tenant_id"]), actor_id=str(user["id"]), action="auth.login",
                   resource_type="user", resource_id=str(user["id"]), trace_id=None, event={"roles": roles})
    return LoginResponse(
        access_token=token,
        expires_in=ttl,
        user=UserOut(
            id=user["id"], username=user["username"], display_name=user["display_name"],
            tenant_id=user["tenant_id"], tenant_slug=user["tenant_slug"], roles=roles,
            permissions=sorted(permissions_for(roles)),
        ),
    )


@auth_router.get("/me", response_model=UserOut, summary="Current user, roles and permissions")
def me(principal=Depends(current_principal)) -> UserOut:
    c = get_container()
    row = c.db.fetch_one("SELECT display_name, username FROM users WHERE id = %s", (principal.user_id,))
    tenant = c.db.fetch_one("SELECT slug FROM tenants WHERE id = %s", (principal.tenant_id,))
    return UserOut(
        id=principal.user_id, username=row["username"] if row else principal.user_id,
        display_name=row["display_name"] if row else "", tenant_id=principal.tenant_id,
        tenant_slug=tenant["slug"] if tenant else "", roles=list(principal.roles),
        permissions=sorted(principal.permissions),
    )


@reference_router.get("", response_model=list[ReferenceApp], summary="PRD-018 reference applications",
                      description="Threat model, architecture, evaluation suite and runbook for each reference app.")
def reference_apps(principal=Depends(current_principal)) -> list[dict]:
    return REFERENCE_APPS


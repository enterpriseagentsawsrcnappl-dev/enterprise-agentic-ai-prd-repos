"""Health, build metadata, login, current user and reference applications (routes/platform.py)."""

from __future__ import annotations

from unittest.mock import MagicMock

import jwt
import pytest

from agentic.identity.auth import verify_token
from agentic.identity.rbac import permissions_for
from agentic.reference.catalog import REFERENCE_APPS
from tests.unit.platform_fakes import TENANT_ID, USER_ID, bearer


@pytest.fixture
def user_row(db, demo_password_hash):
    row = {"id": USER_ID, "username": "dev", "display_name": "Dana Developer", "password_hash": demo_password_hash,
           "roles": ["agent_developer"], "tenant_id": TENANT_ID, "tenant_slug": "acme"}
    db.on("FROM users u JOIN tenants t", row)
    db.on("SELECT display_name, username FROM users", {"display_name": "Dana Developer", "username": "dev"})
    return row


def test_liveness_is_always_ok(client):
    r = client.get("/health/live")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_readiness_ok_when_every_dependency_answers(client, container):
    r = client.get("/health/ready")
    assert r.status_code == 200
    assert r.json() == {
        "status": "ok",
        "checks": {"postgres": "ok", "redis": "ok", "opa": "ok", "llm_provider": "offline",
                   "embedding_provider": "local_hash"},
    }
    container.pdp.health.assert_called_once()


def test_readiness_degraded_when_postgres_is_down(client, container):
    container.db.ping = MagicMock(side_effect=ConnectionError("refused"))
    r = client.get("/health/ready")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "degraded"
    assert body["checks"]["postgres"] == "unavailable"
    assert body["checks"]["redis"] == "ok"


def test_readiness_degraded_when_redis_and_opa_are_down(client, container):
    container.limiter.ping.return_value = False
    container.pdp.health.return_value = False
    body = client.get("/health/ready").json()
    assert body["status"] == "degraded"
    assert body["checks"]["redis"] == "unavailable"
    assert body["checks"]["opa"] == "unavailable"


def test_build_info_is_non_sensitive(client, settings):
    r = client.get("/v1/meta/build")
    assert r.status_code == 200
    body = r.json()
    assert body["version"] == settings.app_version
    assert body["environment"] == settings.environment
    assert body["llm_provider"] == settings.llm_provider
    assert body["embedding_provider"] == settings.embedding_provider
    assert "secret" not in r.text.lower()


def test_login_success_returns_token_user_and_audits(client, container, user_row, settings):
    r = client.post("/v1/auth/login", json={"username": "dev", "password": "Demo#2026"})
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == settings.jwt_ttl_seconds
    assert body["user"] == {
        "id": USER_ID, "username": "dev", "display_name": "Dana Developer", "tenant_id": TENANT_ID,
        "tenant_slug": "acme", "roles": ["agent_developer"],
        "permissions": sorted(permissions_for(["agent_developer"])),
    }
    principal = verify_token(settings, body["access_token"])
    assert principal.user_id == USER_ID and principal.tenant_id == TENANT_ID
    assert principal.roles == ("agent_developer",)

    action = container.audit.record.call_args.kwargs
    assert action["action"] == "auth.login" and action["actor_id"] == USER_ID
    assert action["tenant_id"] == TENANT_ID


def test_login_wrong_password_is_401_and_audited(client, container, user_row):
    r = client.post("/v1/auth/login", json={"username": "dev", "password": "nope"})
    assert r.status_code == 401
    body = r.json()
    assert body["code"] == "INVALID_CREDENTIALS"
    assert set(body) == {"code", "message", "trace_id", "details"}
    assert r.headers["x-trace-id"]
    audit = container.audit.record.call_args.kwargs
    assert audit["action"] == "auth.failed"
    assert audit["actor_id"] == "dev"
    assert audit["event"] == {"reason": "invalid_credentials"}


def test_login_unknown_user_is_401_and_audited(client, container, db):
    r = client.post("/v1/auth/login", json={"username": "ghost", "password": "whatever"})
    assert r.status_code == 401
    assert r.json()["code"] == "INVALID_CREDENTIALS"
    assert container.audit.record.call_args.kwargs["action"] == "auth.failed"


def test_login_validates_body(client):
    r = client.post("/v1/auth/login", json={"username": "", "password": ""})
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["message"] == "Request validation failed"
    assert all({"loc", "msg", "type"} <= set(item) for item in body["details"])


def test_me_returns_current_user_from_token(client, auth, user_row, settings):
    r = client.get("/v1/auth/me", headers=auth("business_user"))
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == USER_ID
    assert body["tenant_slug"] == "acme"
    assert body["roles"] == ["business_user"]
    assert body["permissions"] == sorted(permissions_for(["business_user"]))


def test_me_falls_back_to_token_identity_when_user_row_missing(client, auth, db):
    r = client.get("/v1/auth/me", headers=auth("sre"))
    assert r.status_code == 200
    body = r.json()
    assert body["username"] == USER_ID
    assert body["display_name"] == ""
    assert body["tenant_slug"] == "acme"


def test_me_requires_a_token(client):
    r = client.get("/v1/auth/me")
    assert r.status_code == 401
    assert r.json()["code"] == "UNAUTHENTICATED"


def test_reference_apps_lists_the_catalogue(client, auth):
    r = client.get("/v1/reference-apps", headers=auth("business_user"))
    assert r.status_code == 200
    body = r.json()
    assert len(body) == len(REFERENCE_APPS) and body
    assert {"id", "name", "threat_model", "runbook", "eval_suite"} <= set(body[0])


def test_reference_apps_requires_authentication(client):
    assert client.get("/v1/reference-apps").status_code == 401


def test_token_signed_with_other_secret_is_rejected(client, settings):
    forged = jwt.encode({"iss": settings.jwt_issuer, "aud": settings.jwt_audience, "sub": USER_ID,
                         "tid": TENANT_ID, "roles": ["platform_admin"], "iat": 0, "exp": 9999999999},
                        "not-the-real-secret-but-long-enough-0123", algorithm="HS256")
    r = client.get("/v1/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert r.status_code == 401
    assert r.json()["code"] == "TOKEN_INVALID"


def test_bearer_header_helper_round_trips(settings):
    headers = bearer(settings, "sre")
    token = headers["Authorization"].split(" ", 1)[1]
    assert verify_token(settings, token).roles == ("sre",)

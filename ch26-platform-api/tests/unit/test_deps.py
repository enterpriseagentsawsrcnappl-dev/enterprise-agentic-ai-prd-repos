"""Authentication, permission gates, tenant rate limits and idempotency keys (api/deps.py)."""

from __future__ import annotations

import time

import jwt
import pytest

from agentic.core.errors import AppError
from agentic.platform.api import deps
from agentic.platform.api.deps import get_container, idempotency_key, set_container
from tests.unit.platform_fakes import AGENT_ID, TENANT_ID, USER_ID, agent_row

LIST_AGENTS = "/v1/agents"


def _forge(settings, **claims):
    base = {"iss": settings.jwt_issuer, "aud": settings.jwt_audience, "sub": USER_ID, "tid": TENANT_ID,
            "roles": ["business_user"], "iat": int(time.time()), "exp": int(time.time()) + 600}
    base.update(claims)
    return jwt.encode(base, settings.jwt_secret.get_secret_value(), algorithm="HS256")


def test_missing_authorization_header_is_401(client):
    r = client.get(LIST_AGENTS)
    assert r.status_code == 401
    assert r.json()["code"] == "UNAUTHENTICATED"
    assert r.json()["message"] == "A bearer token is required"


def test_non_bearer_scheme_is_treated_as_unauthenticated(client):
    r = client.get(LIST_AGENTS, headers={"Authorization": "Basic dXNlcjpwYXNz"})
    assert r.status_code == 401
    assert r.json()["code"] == "UNAUTHENTICATED"


def test_garbage_token_is_401_token_invalid(client):
    r = client.get(LIST_AGENTS, headers={"Authorization": "Bearer not-a-jwt"})
    assert r.status_code == 401
    assert r.json()["code"] == "TOKEN_INVALID"


def test_expired_token_is_rejected(client, settings):
    token = _forge(settings, iat=int(time.time()) - 7200, exp=int(time.time()) - 3600)
    r = client.get(LIST_AGENTS, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401
    assert r.json()["code"] == "TOKEN_INVALID"


def test_token_for_another_audience_is_rejected(client, settings):
    token = _forge(settings, aud="some-other-api")
    r = client.get(LIST_AGENTS, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401
    assert r.json()["code"] == "TOKEN_INVALID"


def test_token_without_subject_is_rejected(client, settings):
    token = jwt.encode({"iss": settings.jwt_issuer, "aud": settings.jwt_audience, "tid": TENANT_ID,
                        "iat": int(time.time()), "exp": int(time.time()) + 600},
                       settings.jwt_secret.get_secret_value(), algorithm="HS256")
    r = client.get(LIST_AGENTS, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401
    assert r.json()["code"] == "TOKEN_INVALID"


def test_suspended_tenant_is_403_even_with_a_valid_token(client, db, auth):
    db.on("FROM tenants WHERE id", {"id": TENANT_ID, "slug": "acme", "name": "Acme", "status": "suspended"})
    r = client.get(LIST_AGENTS, headers=auth("platform_admin"))
    assert r.status_code == 403
    assert r.json()["code"] == "TENANT_INACTIVE"


def test_unknown_tenant_is_403(client, db, auth):
    db.on("FROM tenants WHERE id", None)
    r = client.get(LIST_AGENTS, headers=auth("platform_admin"))
    assert r.status_code == 403
    assert r.json()["code"] == "TENANT_INACTIVE"


def test_valid_token_sets_tenant_context_and_lists_agents(client, db, auth):
    db.on("FROM agents WHERE tenant_id = %s ORDER BY", [agent_row()])
    r = client.get(LIST_AGENTS, headers=auth("business_user"))
    assert r.status_code == 200
    assert r.json()["items"][0]["id"] == AGENT_ID
    assert r.headers["x-trace-id"]
    assert r.headers["cache-control"] == "no-store"


def test_missing_permission_is_403_with_required_permission_detail(client, auth):
    r = client.post("/v1/agents", headers=auth("business_user"),
                    json={"name": "policy-helper", "framework": "langgraph", "template": "knowledge"})
    assert r.status_code == 403
    body = r.json()
    assert body["code"] == "FORBIDDEN"
    assert body["details"] == {"required_permission": "agents:write"}


def test_rate_limit_uses_tenant_setting_and_reports_headers(client, container, db, auth):
    db.on("SELECT requests_per_minute FROM tenant_settings", {"requests_per_minute": 7})
    container.limiter.hit.return_value = (True, 6)
    r = client.get(LIST_AGENTS, headers=auth("business_user"))
    assert r.status_code == 200
    assert r.headers["X-RateLimit-Limit"] == "7"
    assert r.headers["X-RateLimit-Remaining"] == "6"
    container.limiter.hit.assert_called_once_with(f"tenant:{TENANT_ID}", 7)


def test_rate_limit_falls_back_to_default_when_no_tenant_row(client, container, db, auth, settings):
    db.on("SELECT requests_per_minute FROM tenant_settings", None)
    r = client.get(LIST_AGENTS, headers=auth("business_user"))
    assert r.status_code == 200
    assert r.headers["X-RateLimit-Limit"] == str(settings.rate_limit_per_minute_default)


def test_rate_limit_exceeded_is_429(client, container, db, auth):
    db.on("SELECT requests_per_minute FROM tenant_settings", {"requests_per_minute": 2})
    container.limiter.hit.return_value = (False, 0)
    r = client.get(LIST_AGENTS, headers=auth("business_user"))
    assert r.status_code == 429
    assert r.json()["code"] == "RATE_LIMITED"
    assert r.json()["details"] == {"limit_per_minute": 2}


def test_idempotency_key_missing_is_400():
    with pytest.raises(AppError) as exc:
        idempotency_key(None)
    assert exc.value.status_code == 400
    assert exc.value.code == "IDEMPOTENCY_KEY_REQUIRED"


@pytest.mark.parametrize("value", ["", "short", "x" * 129])
def test_idempotency_key_length_bounds(value):
    with pytest.raises(AppError) as exc:
        idempotency_key(value)
    assert exc.value.code == "IDEMPOTENCY_KEY_REQUIRED"


def test_idempotency_key_accepts_8_to_128_characters():
    assert idempotency_key("abcdefgh") == "abcdefgh"
    assert idempotency_key("k" * 128) == "k" * 128


def test_get_container_before_initialisation_raises():
    set_container(None)
    with pytest.raises(RuntimeError, match="not been initialised"):
        get_container()


def test_set_container_round_trip(container):
    set_container(container)
    assert get_container() is container
    set_container(None)
    assert deps._container is None


"""App factory: router registration, security headers, trace correlation, error envelope and lifespan (api/main.py)."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from agentic.platform.api import main as main_module
from agentic.platform.api.deps import get_container
from agentic.platform.api.main import TAGS, create_app

TRACE = "0af7651916cd43dd8448eb211c80319c"


@pytest.fixture
def plain_client():
    """A client for the bare app without a container; only used for routes that need none."""
    return TestClient(create_app(), raise_server_exceptions=False)


def test_every_router_is_mounted_with_documented_tags(plain_client):
    spec = plain_client.get("/openapi.json").json()
    tags_in_spec = {t["name"] for t in spec["tags"]}
    assert tags_in_spec == {t["name"] for t in TAGS}
    paths = spec["paths"]
    for expected in ("/health/live", "/v1/meta/build", "/v1/auth/login", "/v1/agents", "/v1/runs/{run_id}",
                     "/v1/approvals", "/v1/knowledge/search", "/v1/tools", "/v1/policies/simulate",
                     "/v1/memory", "/v1/connectors", "/v1/evaluations/runs", "/v1/tenants/current",
                     "/v1/governance/audit", "/v1/observability/summary", "/v1/reference-apps"):
        assert any(p == expected or p.startswith(expected) for p in paths), expected


def test_docs_and_openapi_are_served(plain_client):
    assert plain_client.get("/docs").status_code == 200
    assert plain_client.get("/openapi.json").json()["info"]["title"] == "Enterprise Agentic AI Platform API"


def test_security_headers_on_every_response(client):
    r = client.get("/health/live")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert len(r.headers["x-trace-id"]) == 32
    # Cache-Control is only forced on the versioned API, not on health probes.
    assert "cache-control" not in r.headers


def test_no_store_on_v1_paths(client, auth):
    r = client.get("/v1/meta/build")
    assert r.headers["cache-control"] == "no-store"


def test_traceparent_trace_id_is_propagated_to_headers_and_envelope(client):
    r = client.get("/v1/agents", headers={"traceparent": f"00-{TRACE}-b7ad6b7169203331-01"})
    assert r.status_code == 401
    assert r.headers["x-trace-id"] == TRACE
    assert r.json()["trace_id"] == TRACE


def test_error_envelope_carries_trace_id_matching_header(client):
    r = client.get("/v1/agents")
    assert r.json()["trace_id"] == r.headers["x-trace-id"]


def test_unknown_path_uses_the_error_envelope(plain_client):
    r = plain_client.get("/v1/does-not-exist")
    assert r.status_code == 404
    body = r.json()
    assert body["code"] == "NOT_FOUND"
    assert set(body) == {"code", "message", "trace_id", "details"}


def test_wrong_method_uses_the_error_envelope(plain_client):
    r = plain_client.delete("/health/live")
    assert r.status_code == 405
    assert r.json()["code"] == "METHOD_NOT_ALLOWED"


def test_unhandled_exception_is_a_generic_500_without_internals(client, container):
    container.knowledge.list_collections = MagicMock(side_effect=RuntimeError("secret connection string"))
    from tests.unit.platform_fakes import bearer

    headers = bearer(container.settings, "business_user")
    tc = TestClient(create_app(), raise_server_exceptions=False)
    r = tc.get("/v1/knowledge/collections", headers=headers)
    assert r.status_code == 500
    body = r.json()
    assert body["code"] == "INTERNAL_ERROR"
    assert "secret" not in r.text
    assert body["trace_id"]


def test_cors_is_off_by_default(client):
    r = client.options("/health/live", headers={"Origin": "https://evil.example",
                                                "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in r.headers


def test_cors_allows_only_configured_origins(monkeypatch, settings, container):
    configured = settings.model_copy(update={"cors_origins": "https://studio.example.com, https://ops.example.com"})
    monkeypatch.setattr(main_module, "get_settings", lambda: configured)
    tc = TestClient(create_app())
    allowed = tc.options("/health/live", headers={"Origin": "https://studio.example.com",
                                                  "Access-Control-Request-Method": "GET"})
    assert allowed.headers["access-control-allow-origin"] == "https://studio.example.com"
    denied = tc.options("/health/live", headers={"Origin": "https://evil.example",
                                                 "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in denied.headers


def test_lifespan_builds_container_seeds_demo_and_shuts_down(monkeypatch, settings, container):
    from agentic.platform import bootstrap

    built = MagicMock(return_value=container)
    seeded = MagicMock()
    monkeypatch.setattr(main_module, "build_container", built)
    monkeypatch.setattr(main_module, "get_settings", lambda: settings)
    monkeypatch.setattr(main_module, "configure_logging", MagicMock())
    monkeypatch.setattr(main_module, "configure_tracing", MagicMock())
    monkeypatch.setattr(bootstrap, "seed_demo", seeded)
    container.db.open = MagicMock()
    container.shutdown = MagicMock()

    with TestClient(create_app()) as tc:
        assert tc.get("/health/live").status_code == 200
        assert get_container() is container
        built.assert_called_once_with(settings)
        container.db.open.assert_called_once()
        seeded.assert_called_once_with(container)

    container.shutdown.assert_called_once()
    with pytest.raises(RuntimeError):
        get_container()


def test_lifespan_skips_seed_when_demo_seed_disabled(monkeypatch, settings, container):
    from agentic.platform import bootstrap

    seeded = MagicMock()
    monkeypatch.setattr(main_module, "build_container", MagicMock(return_value=container))
    monkeypatch.setattr(main_module, "get_settings", lambda: settings.model_copy(update={"demo_seed": False}))
    monkeypatch.setattr(main_module, "configure_logging", MagicMock())
    monkeypatch.setattr(main_module, "configure_tracing", MagicMock())
    monkeypatch.setattr(bootstrap, "seed_demo", seeded)
    container.shutdown = MagicMock()

    with TestClient(create_app()):
        pass
    seeded.assert_not_called()
    container.shutdown.assert_called_once()



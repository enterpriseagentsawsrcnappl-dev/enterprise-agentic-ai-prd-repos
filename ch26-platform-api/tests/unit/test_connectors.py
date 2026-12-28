"""Enterprise connectors and the public sample feed (routes/connectors.py)."""

from __future__ import annotations

import json
from pathlib import Path

from tests.unit.platform_fakes import COLLECTION_ID, CONNECTOR_ID, TENANT_ID, USER_ID, connector_row

CONNECTORS = "/v1/connectors"
REPO_ROOT = Path(__file__).resolve().parents[2]
FEED_PATH = REPO_ROOT / "samples" / "feed.json"
BODY = {
    "name": "acme-kb-sync",
    "kind": "http_json",
    "collection_id": COLLECTION_ID,
    "config": {"base_url": "https://kb.example.com", "path": "/v1/articles", "allowlisted_hosts": ["kb.example.com"]},
}


def test_sample_feed_is_public_and_matches_the_seed_file(client, container):
    container.settings = container.settings.model_copy(update={"samples_dir": str(REPO_ROOT / "samples")})
    r = client.get(f"{CONNECTORS}/sample-feed")
    assert r.status_code == 200
    assert r.json() == json.loads(FEED_PATH.read_text())


def test_sample_feed_reads_from_configured_samples_dir(client, container, tmp_path):
    (tmp_path / "feed.json").write_text(json.dumps({"items": [{"id": "only"}]}))
    container.settings = container.settings.model_copy(update={"samples_dir": str(tmp_path)})
    r = client.get(f"{CONNECTORS}/sample-feed")
    assert r.status_code == 200 and r.json() == {"items": [{"id": "only"}]}


def test_list_connectors_trims_to_limit(client, container, auth):
    container.connectors.list.return_value = [connector_row(), connector_row()]
    body = client.get(f"{CONNECTORS}?limit=1", headers=auth("security_admin")).json()
    assert len(body["items"]) == 1 and body["next_cursor"] is None
    container.connectors.list.assert_called_once_with(TENANT_ID)


def test_list_connectors_requires_connectors_manage(client, auth):
    assert client.get(CONNECTORS, headers=auth("business_user")).status_code == 403


def test_create_connector_returns_201_and_audits(client, container, auth):
    container.connectors.create.return_value = connector_row()
    r = client.post(CONNECTORS, headers=auth("security_admin"), json=BODY)
    assert r.status_code == 201
    assert r.json()["id"] == CONNECTOR_ID and r.json()["status"] == "configured"
    args = container.connectors.create.call_args.args
    assert args[0] == TENANT_ID and args[1] == "acme-kb-sync" and args[3] == COLLECTION_ID
    assert args[2]["allowlisted_hosts"] == ["kb.example.com"]
    audit = container.audit.record.call_args.kwargs
    assert audit["action"] == "connector.created" and audit["event"] == {"kind": "http_json"}


def test_create_connector_egress_denied_surfaces_as_422(client, container, auth):
    from agentic.core.errors import AppError

    container.connectors.create.side_effect = AppError(422, "EGRESS_DENIED", "Destination is private")
    body = dict(BODY, config=dict(BODY["config"], base_url="https://169.254.169.254"))
    r = client.post(CONNECTORS, headers=auth("security_admin"), json=body)
    assert r.status_code == 422 and r.json()["code"] == "EGRESS_DENIED"


def test_create_connector_requires_allowlist_and_absolute_path(client, auth):
    no_hosts = dict(BODY, config=dict(BODY["config"], allowlisted_hosts=[]))
    assert client.post(CONNECTORS, headers=auth("security_admin"), json=no_hosts).status_code == 422
    relative = dict(BODY, config=dict(BODY["config"], path="v1/articles"))
    assert client.post(CONNECTORS, headers=auth("security_admin"), json=relative).status_code == 422


def test_test_connector_records_health(client, container, auth):
    container.connectors.test.return_value = dict(connector_row(), last_health={
        "ok": True, "checked_at": "2026-12-27T10:00:00Z", "message": "reachable"})
    r = client.post(f"{CONNECTORS}/{CONNECTOR_ID}/test", headers=auth("security_admin"))
    assert r.status_code == 200 and r.json()["last_health"]["ok"] is True
    container.connectors.test.assert_called_once_with(TENANT_ID, CONNECTOR_ID)


def test_enable_connector_after_test_is_audited(client, container, auth):
    container.connectors.set_enabled.return_value = connector_row(status="enabled")
    r = client.post(f"{CONNECTORS}/{CONNECTOR_ID}/enable", headers=auth("security_admin"))
    assert r.status_code == 200 and r.json()["status"] == "enabled"
    container.connectors.set_enabled.assert_called_once_with(TENANT_ID, CONNECTOR_ID, True)
    assert container.audit.record.call_args.kwargs["action"] == "connector.enabled"


def test_disable_connector_is_audited(client, container, auth):
    container.connectors.set_enabled.return_value = connector_row(status="disabled")
    r = client.post(f"{CONNECTORS}/{CONNECTOR_ID}/disable", headers=auth("security_admin"))
    assert r.status_code == 200 and r.json()["status"] == "disabled"
    container.connectors.set_enabled.assert_called_once_with(TENANT_ID, CONNECTOR_ID, False)
    assert container.audit.record.call_args.kwargs["action"] == "connector.disabled"


def test_sync_reports_items_and_audits(client, container, auth):
    container.connectors.sync.return_value = {"connector": connector_row(status="enabled"),
                                              "items_ingested": 2, "cursor": "2026-12-27T10:00:00Z"}
    r = client.post(f"{CONNECTORS}/{CONNECTOR_ID}/sync", headers=auth("security_admin"))
    assert r.status_code == 200
    assert r.json()["items_ingested"] == 2 and r.json()["cursor"] == "2026-12-27T10:00:00Z"
    container.connectors.sync.assert_called_once_with(TENANT_ID, USER_ID, CONNECTOR_ID)
    assert container.audit.record.call_args.kwargs["event"] == {"items_ingested": 2}


def test_connector_lifecycle_requires_manage_permission(client, container, auth):
    for path in (f"/{CONNECTOR_ID}/test", f"/{CONNECTOR_ID}/enable", f"/{CONNECTOR_ID}/disable",
                 f"/{CONNECTOR_ID}/sync"):
        assert client.post(f"{CONNECTORS}{path}", headers=auth("agent_developer")).status_code == 403
    container.connectors.sync.assert_not_called()
    container.connectors.set_enabled.assert_not_called()


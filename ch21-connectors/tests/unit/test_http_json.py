"""Unit tests for agentic.connectors.http_json.

DNS is replaced by an in-process table (unknown names raise gaierror, so real resolution never
runs) and HTTP goes through httpx.MockTransport, so no network or database is touched.
"""

from __future__ import annotations

import json
import socket
from typing import Any, Callable
from uuid import uuid4

import httpx
import pytest
from psycopg.types.json import Jsonb

from agentic.connectors import http_json
from agentic.connectors.http_json import ConnectorService, check_destination, load_sample_feed
from agentic.core.config import Settings
from agentic.core.errors import AppError

TENANT = "tenant-a"
PUBLIC_IP = "93.184.216.34"
DNS: dict[str, list[str]] = {
    "api.example.com": [PUBLIC_IP],
    "meta.example.com": ["169.254.169.254"],
    "mixed.example.com": [PUBLIC_IP, "10.0.0.7"],
    "internal.example.com": ["10.0.0.5"],
}


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    def getaddrinfo(host: str, port: Any, *args: Any, **kwargs: Any) -> list[tuple[Any, ...]]:
        if host in DNS:
            addresses = DNS[host]
        else:
            try:
                socket.inet_pton(socket.AF_INET, host)
                addresses = [host]  # IP literal resolves to itself
            except OSError:
                try:
                    socket.inet_pton(socket.AF_INET6, host)
                    addresses = [host]
                except OSError as exc:
                    raise socket.gaierror(f"no such host in fake DNS: {host}") from exc
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (addr, 0)) for addr in addresses]

    monkeypatch.setattr(http_json.socket, "getaddrinfo", getaddrinfo)


def _settings(allow_private: bool = False) -> Settings:
    return Settings(_env_file=None, allow_private_egress=allow_private)


def _expect_denied(url: str, allowlist: list[str], allow_private: bool = False) -> AppError:
    with pytest.raises(AppError) as exc:
        check_destination(url, allowlist, _settings(allow_private))
    assert exc.value.status_code == 422
    assert exc.value.code == "EGRESS_DENIED"
    return exc.value


# ---------- check_destination ----------

def test_public_https_host_on_allowlist_is_allowed() -> None:
    check_destination("https://api.example.com/v1/items", ["api.example.com"], _settings())


def test_allowlist_match_is_case_insensitive() -> None:
    check_destination("https://API.example.com/v1", ["Api.Example.COM"], _settings())


def test_host_not_on_allowlist_is_refused() -> None:
    err = _expect_denied("https://api.example.com/v1", ["other.example.com"])
    assert "allowlist" in err.message


def test_non_http_scheme_is_refused() -> None:
    err = _expect_denied("ftp://api.example.com/v1", ["api.example.com"])
    assert "http(s)" in err.message


def test_plain_http_refused_without_private_egress() -> None:
    err = _expect_denied("http://api.example.com/v1", ["api.example.com"])
    assert "Plain http" in err.message


def test_plain_http_allowed_when_private_egress_enabled() -> None:
    check_destination("http://api.example.com/v1", ["api.example.com"], _settings(allow_private=True))


@pytest.mark.parametrize("url", [
    "https://169.254.169.254/latest/meta-data",
    "http://169.254.169.254/latest/meta-data",
    "https://meta.example.com/v1",
])
def test_link_local_and_metadata_refused_even_with_private_egress(url: str) -> None:
    host = url.split("//", 1)[1].split("/", 1)[0]
    err = _expect_denied(url, [host], allow_private=True)
    assert "Link-local" in err.message


@pytest.mark.parametrize("url, host", [
    ("https://10.1.2.3/x", "10.1.2.3"),
    ("https://127.0.0.1/x", "127.0.0.1"),
    ("https://224.0.0.1/x", "224.0.0.1"),
    ("https://240.0.0.1/x", "240.0.0.1"),
    ("https://[::1]/x", "::1"),
    ("https://internal.example.com/x", "internal.example.com"),
    ("https://mixed.example.com/x", "mixed.example.com"),
])
def test_private_loopback_multicast_reserved_addresses_refused(url: str, host: str) -> None:
    err = _expect_denied(url, [host])
    assert "private address" in err.message


def test_unresolvable_host_is_refused_as_private() -> None:
    err = _expect_denied("https://nowhere.invalid/x", ["nowhere.invalid"])
    assert "private address" in err.message


def test_private_address_allowed_when_private_egress_enabled() -> None:
    check_destination("https://internal.example.com/x", ["internal.example.com"], _settings(allow_private=True))
    check_destination("https://10.1.2.3/x", ["10.1.2.3"], _settings(allow_private=True))


def test_unparseable_url_without_host_is_refused() -> None:
    err = _expect_denied("not-a-url", ["x"])
    assert "http(s)" in err.message


# ---------- service fakes ----------

class FakeDB:
    """Routes SQL to canned results by a unique substring; records every statement."""

    def __init__(self) -> None:
        self.one: dict[str, Any] = {}
        self.many: dict[str, Any] = {}
        self.executed: list[tuple[str, Any]] = []

    @staticmethod
    def _pick(table: dict[str, Any], sql: str, params: Any) -> Any:
        for key, value in table.items():
            if key in sql:
                return value(params) if callable(value) else value
        raise AssertionError(f"unexpected SQL: {sql}")

    def fetch_one(self, sql: str, params: Any = None) -> Any:
        return self._pick(self.one, sql, params)

    def fetch_all(self, sql: str, params: Any = None) -> Any:
        return self._pick(self.many, sql, params)

    def execute(self, sql: str, params: Any = None) -> None:
        self.executed.append((sql, params))


class FakeKnowledge:
    def __init__(self, created: bool = True, missing_collection: bool = False) -> None:
        self.created = created
        self.missing_collection = missing_collection
        self.collections: list[tuple[str, str]] = []
        self.ingested: list[dict[str, Any]] = []

    def get_collection(self, tenant_id: str, collection_id: str) -> dict[str, Any]:
        self.collections.append((tenant_id, collection_id))
        if self.missing_collection:
            raise AppError(404, "NOT_FOUND", "Collection not found")
        return {"id": collection_id}

    def ingest(self, **kwargs: Any) -> tuple[dict[str, Any], bool]:
        self.ingested.append(kwargs)
        return {"id": uuid4()}, self.created


def _connector_row(**overrides: Any) -> dict[str, Any]:
    row = {
        "id": uuid4(),
        "name": "crm",
        "kind": "http_json",
        "status": "enabled",
        "config": {"base_url": "https://api.example.com", "path": "/v1/items",
                   "allowlisted_hosts": ["api.example.com"]},
        "collection_id": uuid4(),
        "last_health": {"ok": True, "checked_at": "x", "message": "ok"},
        "last_sync": None,
        "created_at": "2026-01-01",
    }
    row.update(overrides)
    return row


def _service(db: FakeDB, knowledge: FakeKnowledge | None = None,
             allow_private: bool = False) -> tuple[ConnectorService, FakeKnowledge]:
    knowledge = knowledge or FakeKnowledge()
    return ConnectorService(db, knowledge, _settings(allow_private)), knowledge  # type: ignore[arg-type]


def _db_with_connector(row: dict[str, Any] | Callable[[], dict[str, Any]]) -> FakeDB:
    db = FakeDB()
    if callable(row):
        db.one["SELECT id, name"] = lambda params: row()
    else:
        db.one["SELECT id, name"] = row
    return db


def _mock_http(monkeypatch: pytest.MonkeyPatch, handler: Callable[[httpx.Request], httpx.Response]) -> list[str]:
    seen: list[str] = []
    real_client = httpx.Client

    def wrapped(handler_fn: Callable[[httpx.Request], httpx.Response]) -> Callable[[httpx.Request], httpx.Response]:
        def inner(request: httpx.Request) -> httpx.Response:
            seen.append(str(request.url))
            return handler_fn(request)
        return inner

    def factory(*args: Any, **kwargs: Any) -> httpx.Client:
        kwargs["transport"] = httpx.MockTransport(wrapped(handler))
        return real_client(*args, **kwargs)

    monkeypatch.setattr(http_json.httpx, "Client", factory)
    return seen


def _items_response(items: Any) -> Callable[[httpx.Request], httpx.Response]:
    return lambda request: httpx.Response(200, json=items)


# ---------- create ----------

CREATE_CFG = {"base_url": "https://api.example.com/", "path": "/v1/items",
              "allowlisted_hosts": ["api.example.com"]}


def test_create_inserts_connector_and_returns_it() -> None:
    db = FakeDB()
    new_id = uuid4()
    db.one["count(*) AS n FROM connectors"] = {"n": 1}
    db.one["INSERT INTO connectors"] = lambda params: {"id": new_id}
    db.one["SELECT id, name"] = _connector_row(id=new_id)
    svc, knowledge = _service(db)

    out = svc.create(TENANT, "crm", CREATE_CFG, "col-1")

    assert out["id"] == new_id
    assert knowledge.collections == [(TENANT, "col-1")]


def test_create_passes_expected_insert_params() -> None:
    db = FakeDB()
    captured: dict[str, Any] = {}
    db.one["count(*) AS n FROM connectors"] = {"n": 0}

    def insert(params: Any) -> dict[str, Any]:
        captured["params"] = params
        return {"id": uuid4()}

    db.one["INSERT INTO connectors"] = insert
    db.one["SELECT id, name"] = _connector_row()
    svc, _ = _service(db)
    svc.create(TENANT, "crm", CREATE_CFG, "col-1")

    tenant, name, kind, config, collection = captured["params"]
    assert (tenant, name, kind, collection) == (TENANT, "crm", "http_json", "col-1")
    assert isinstance(config, Jsonb)
    assert config.obj == CREATE_CFG


def test_create_collection_lookup_failure_propagates() -> None:
    svc, _ = _service(FakeDB(), FakeKnowledge(missing_collection=True))
    with pytest.raises(AppError) as exc:
        svc.create(TENANT, "crm", CREATE_CFG, "missing")
    assert exc.value.code == "NOT_FOUND"


def test_create_requires_allowlist() -> None:
    cfg = {**CREATE_CFG, "allowlisted_hosts": []}
    svc, _ = _service(FakeDB())
    with pytest.raises(AppError) as exc:
        svc.create(TENANT, "crm", cfg, "col-1")
    assert exc.value.status_code == 422
    assert exc.value.code == "VALIDATION_ERROR"


def test_create_refuses_bad_destination_before_insert() -> None:
    db = FakeDB()
    svc, _ = _service(db)
    cfg = {**CREATE_CFG, "base_url": "https://169.254.169.254"}
    with pytest.raises(AppError) as exc:
        svc.create(TENANT, "crm", cfg, "col-1")
    assert exc.value.code == "EGRESS_DENIED"
    assert db.executed == []


def test_create_enforces_tenant_quota() -> None:
    db = FakeDB()
    db.one["count(*) AS n FROM connectors"] = {"n": 5}
    svc, _ = _service(db)
    with pytest.raises(AppError) as exc:
        svc.create(TENANT, "crm", CREATE_CFG, "col-1")
    assert exc.value.status_code == 429
    assert exc.value.code == "QUOTA_EXCEEDED"


def test_create_tolerates_missing_count_row() -> None:
    db = FakeDB()
    db.one["count(*) AS n FROM connectors"] = None
    db.one["INSERT INTO connectors"] = {"id": uuid4()}
    db.one["SELECT id, name"] = _connector_row()
    svc, _ = _service(db)
    assert svc.create(TENANT, "crm", CREATE_CFG, "col-1")["name"] == "crm"


def test_create_name_conflict_returns_409() -> None:
    db = FakeDB()
    db.one["count(*) AS n FROM connectors"] = {"n": 0}
    db.one["INSERT INTO connectors"] = None  # ON CONFLICT DO NOTHING returns no row
    svc, _ = _service(db)
    with pytest.raises(AppError) as exc:
        svc.create(TENANT, "crm", CREATE_CFG, "col-1")
    assert exc.value.status_code == 409
    assert "already exists" in exc.value.message


# ---------- list / get ----------

def test_list_and_get_are_tenant_scoped() -> None:
    db = FakeDB()
    row = _connector_row()
    db.many["SELECT id, name"] = [row]
    db.one["SELECT id, name"] = row
    svc, _ = _service(db)
    assert svc.list(TENANT) == [row]
    assert svc.get(TENANT, str(row["id"])) == row


def test_get_missing_connector_raises_not_found() -> None:
    db = FakeDB()
    db.one["SELECT id, name"] = None
    svc, _ = _service(db)
    with pytest.raises(AppError) as exc:
        svc.get(TENANT, "nope")
    assert exc.value.status_code == 404


# ---------- test (health check) ----------

def test_test_marks_reachable_connector_healthy(monkeypatch: pytest.MonkeyPatch) -> None:
    _mock_http(monkeypatch, _items_response({"items": [{"id": 1}, {"id": 2}]}))
    row = _connector_row(status="disabled")
    db = _db_with_connector(row)
    svc, _ = _service(db)

    out = svc.test(TENANT, str(row["id"]))

    sql, params = db.executed[-1]
    assert "UPDATE connectors SET last_health" in sql
    health, status, cid = params
    assert isinstance(health, Jsonb)
    assert health.obj["ok"] is True
    assert health.obj["message"] == "2 items reachable"
    assert status == "configured"  # disabled connector becomes configured, not enabled
    assert cid == str(row["id"])
    assert out is not None


def test_test_keeps_enabled_status_when_healthy(monkeypatch: pytest.MonkeyPatch) -> None:
    _mock_http(monkeypatch, _items_response([{"id": 1}]))
    row = _connector_row(status="enabled")
    db = _db_with_connector(row)
    svc, _ = _service(db)
    svc.test(TENANT, str(row["id"]))
    _, params = db.executed[-1]
    assert params[1] == "enabled"


def test_test_caps_reported_items_at_200(monkeypatch: pytest.MonkeyPatch) -> None:
    _mock_http(monkeypatch, _items_response([{"id": i} for i in range(250)]))
    row = _connector_row()
    db = _db_with_connector(row)
    svc, _ = _service(db)
    svc.test(TENANT, str(row["id"]))
    health = db.executed[-1][1][0].obj
    assert health["message"] == "200 items reachable"


def test_test_upstream_http_error_marks_connector_in_error(monkeypatch: pytest.MonkeyPatch) -> None:
    _mock_http(monkeypatch, lambda request: httpx.Response(500))
    row = _connector_row()
    db = _db_with_connector(row)
    svc, _ = _service(db)
    svc.test(TENANT, str(row["id"]))
    health, status, _ = db.executed[-1][1]
    assert health.obj["ok"] is False
    assert health.obj["message"] == "UPSTREAM_ERROR"
    assert status == "error"


def test_test_network_failure_reports_network_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    _mock_http(monkeypatch, boom)
    row = _connector_row()
    db = _db_with_connector(row)
    svc, _ = _service(db)
    svc.test(TENANT, str(row["id"]))
    health, status, _ = db.executed[-1][1]
    assert health.obj["message"] == "NETWORK_ERROR"
    assert status == "error"


def test_test_egress_denial_is_recorded_as_failed_health(monkeypatch: pytest.MonkeyPatch) -> None:
    row = _connector_row(config={"base_url": "https://169.254.169.254", "path": "/x",
                                 "allowlisted_hosts": ["169.254.169.254"]})
    db = _db_with_connector(row)
    svc, _ = _service(db)
    svc.test(TENANT, str(row["id"]))
    health, status, _ = db.executed[-1][1]
    assert health.obj["message"] == "EGRESS_DENIED"
    assert status == "error"


@pytest.mark.parametrize("body", [{"items": "not-a-list"}, {"other": []}, "plain-string"])
def test_test_rejects_unexpected_payload_shape(monkeypatch: pytest.MonkeyPatch, body: Any) -> None:
    _mock_http(monkeypatch, _items_response(body))
    row = _connector_row()
    db = _db_with_connector(row)
    svc, _ = _service(db)
    svc.test(TENANT, str(row["id"]))
    assert db.executed[-1][1][0].obj["message"] == "UPSTREAM_ERROR"


def test_fetch_accepts_bare_list_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = _mock_http(monkeypatch, _items_response([{"id": 1}]))
    row = _connector_row()
    svc, _ = _service(_db_with_connector(row))
    assert svc._fetch(row) == [{"id": 1}]
    assert seen == ["https://api.example.com/v1/items"]


# ---------- set_enabled ----------

def test_enable_requires_a_test_result() -> None:
    row = _connector_row(last_health=None, status="configured")
    svc, _ = _service(_db_with_connector(row))
    with pytest.raises(AppError) as exc:
        svc.set_enabled(TENANT, str(row["id"]), True)
    assert exc.value.status_code == 409


def test_enable_refused_after_failed_test() -> None:
    row = _connector_row(last_health={"ok": False, "message": "UPSTREAM_ERROR"}, status="error")
    svc, _ = _service(_db_with_connector(row))
    with pytest.raises(AppError) as exc:
        svc.set_enabled(TENANT, str(row["id"]), True)
    assert exc.value.code == "CONFLICT"


def test_enable_after_passing_test_updates_status() -> None:
    row = _connector_row(last_health={"ok": True}, status="configured")
    db = _db_with_connector(row)
    svc, _ = _service(db)
    svc.set_enabled(TENANT, str(row["id"]), True)
    sql, params = db.executed[-1]
    assert "UPDATE connectors SET status" in sql
    assert params == ("enabled", str(row["id"]))


def test_disable_does_not_require_a_passing_test() -> None:
    row = _connector_row(last_health=None, status="enabled")
    db = _db_with_connector(row)
    svc, _ = _service(db)
    svc.set_enabled(TENANT, str(row["id"]), False)
    assert db.executed[-1][1] == ("disabled", str(row["id"]))


# ---------- sync ----------

def _sync_db(row: dict[str, Any]) -> FakeDB:
    db = _db_with_connector(row)
    return db


def test_sync_requires_enabled_connector() -> None:
    row = _connector_row(status="configured")
    svc, _ = _service(_sync_db(row))
    with pytest.raises(AppError) as exc:
        svc.sync(TENANT, "actor", str(row["id"]))
    assert exc.value.status_code == 409


def test_sync_ingests_items_and_advances_cursor(monkeypatch: pytest.MonkeyPatch) -> None:
    items = [
        {"id": "a1", "title": "Hello", "body": "World", "updated_at": "2026-01-02"},
        {"id": "b2", "title": "", "body": "", "updated_at": "2026-01-09"},  # empty body: skipped
        {"id": "c3", "title": "Later", "body": "", "updated_at": "2026-01-05"},
    ]
    _mock_http(monkeypatch, _items_response({"items": items}))
    row = _connector_row()
    db = _sync_db(row)
    knowledge = FakeKnowledge(created=True)
    svc, _ = _service(db, knowledge)

    out = svc.sync(TENANT, "actor-1", str(row["id"]))

    assert out["items_ingested"] == 2
    assert out["cursor"] == "2026-01-05"  # b2 was skipped, so it does not move the cursor
    assert len(knowledge.ingested) == 2
    first = knowledge.ingested[0]
    assert first["tenant_id"] == TENANT
    assert first["actor_id"] == "actor-1"
    assert first["file_name"] == "a1.md"
    assert first["data"] == b"Hello\n\nWorld"
    assert first["source_uri"] == f"connector://crm/a1"
    assert knowledge.ingested[1]["data"] == b"Later"
    sql, params = db.executed[-1]
    assert "UPDATE connectors SET last_sync" in sql
    last_sync, cid = params
    assert last_sync.obj["items_ingested"] == 2
    assert last_sync.obj["cursor"] == "2026-01-05"


def test_sync_filters_items_at_or_before_checkpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    items = [
        {"id": "old", "title": "Old", "body": "x", "updated_at": "2026-01-01"},
        {"id": "new", "title": "New", "body": "y", "updated_at": "2026-01-03"},
    ]
    _mock_http(monkeypatch, _items_response(items))
    row = _connector_row(last_sync={"cursor": "2026-01-02"})
    knowledge = FakeKnowledge()
    svc, _ = _service(_sync_db(row), knowledge)

    out = svc.sync(TENANT, "actor", str(row["id"]))

    assert [k["file_name"] for k in knowledge.ingested] == ["new.md"]
    assert out["cursor"] == "2026-01-03"


def test_sync_counts_only_newly_created_documents(monkeypatch: pytest.MonkeyPatch) -> None:
    _mock_http(monkeypatch, _items_response([{"id": "a", "title": "t", "updated_at": "2026-02-01"}]))
    row = _connector_row()
    knowledge = FakeKnowledge(created=False)
    svc, _ = _service(_sync_db(row), knowledge)
    out = svc.sync(TENANT, "actor", str(row["id"]))
    assert out["items_ingested"] == 0
    # cursor still advances even when the document already existed
    assert out["cursor"] == "2026-02-01"


def test_sync_cursor_never_moves_backwards(monkeypatch: pytest.MonkeyPatch) -> None:
    items = [
        {"id": "a", "title": "A", "updated_at": "2026-01-05"},
        {"id": "b", "title": "B", "updated_at": "2026-01-03"},
    ]
    _mock_http(monkeypatch, _items_response(items))
    row = _connector_row()
    svc, _ = _service(_sync_db(row))
    assert svc.sync(TENANT, "actor", str(row["id"]))["cursor"] == "2026-01-05"


def test_sync_without_timestamps_keeps_cursor_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    _mock_http(monkeypatch, _items_response([{"title": "no id, no date"}]))
    row = _connector_row()
    knowledge = FakeKnowledge()
    svc, _ = _service(_sync_db(row), knowledge)
    out = svc.sync(TENANT, "actor", str(row["id"]))
    assert out["cursor"] is None
    assert knowledge.ingested[0]["file_name"] == "item.md"
    assert knowledge.ingested[0]["source_uri"] == "connector://crm/"


def test_sync_propagates_upstream_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    _mock_http(monkeypatch, lambda request: httpx.Response(503))
    row = _connector_row()
    svc, _ = _service(_sync_db(row))
    with pytest.raises(AppError) as exc:
        svc.sync(TENANT, "actor", str(row["id"]))
    assert exc.value.code == "UPSTREAM_ERROR"


def test_sync_refuses_destination_that_became_private(monkeypatch: pytest.MonkeyPatch) -> None:
    row = _connector_row(config={"base_url": "https://internal.example.com", "path": "/x",
                                 "allowlisted_hosts": ["internal.example.com"]})
    svc, _ = _service(_sync_db(row))
    with pytest.raises(AppError) as exc:
        svc.sync(TENANT, "actor", str(row["id"]))
    assert exc.value.code == "EGRESS_DENIED"


# ---------- sample feed loader ----------

def test_load_sample_feed_reads_json(tmp_path: Any) -> None:
    path = tmp_path / "feed.json"
    path.write_text(json.dumps({"items": [{"id": 1}]}), encoding="utf-8")
    assert load_sample_feed(str(path)) == {"items": [{"id": 1}]}

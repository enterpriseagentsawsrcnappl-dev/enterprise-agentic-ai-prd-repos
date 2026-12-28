"""Unit tests for governed agent memory (PRD-008) against an in-memory fake database."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from agentic.core.errors import AppError
from agentic.memory import service as svc
from agentic.memory.service import MemoryService, redact

TENANT = "tenant-a"
OTHER_TENANT = "tenant-b"
ALICE = "alice"
BOB = "bob"
AGENT_1 = str(uuid.UUID(int=1))
AGENT_2 = str(uuid.UUID(int=2))


class FakeDB:
    """Minimal in-memory stand-in for agentic.core.db.Database.

    It understands only the statements MemoryService issues and records them so tests can
    assert tenant and principal scoping.
    """

    def __init__(self) -> None:
        self.records: list[dict] = []
        self.settings: dict[str, bool] = {}
        self.statements: list[str] = []

    # --- Database API -------------------------------------------------------
    def fetch_one(self, sql, params=()):
        self.statements.append(sql)
        if "FROM tenant_settings" in sql:
            if params[0] not in self.settings:
                return None
            return {"memory_enabled": self.settings[params[0]]}
        if "INSERT INTO memory_records" in sql:
            tenant_id, principal_id, agent_id, mtype, content, provenance, expires = params
            row = {
                "id": uuid.uuid4(),
                "principal_id": principal_id,
                "agent_id": agent_id,
                "memory_type": mtype,
                "content": content.obj,
                "provenance": provenance.obj,
                "expires_at": expires,
                "created_at": datetime.now(timezone.utc) + timedelta(microseconds=len(self.records)),
                "tenant_id": tenant_id,
            }
            self.records.append(row)
            return {k: v for k, v in row.items() if k != "tenant_id"}
        raise AssertionError(f"unexpected fetch_one: {sql}")

    def fetch_all(self, sql, params=()):
        self.statements.append(sql)
        now = datetime.now(timezone.utc)
        if "AND (agent_id IS NULL" in sql:  # recall
            tenant_id, principal_id, agent_id = params
            out = []
            for r in self.records:
                if r["tenant_id"] != tenant_id or r["principal_id"] != principal_id:
                    continue
                if not (r["agent_id"] is None or (agent_id is not None and r["agent_id"] == agent_id)):
                    continue
                if r["expires_at"] is not None and not r["expires_at"] > now:
                    continue
                out.append(self._public(r))
            return sorted(out, key=lambda x: x["created_at"], reverse=True)[:200]
        if "ORDER BY created_at DESC, id DESC" in sql:  # list
            it = iter(params)
            where = []
            tenant_id = next(it)
            rows = [r for r in self.records if r["tenant_id"] == tenant_id]
            if "principal_id = %s" in sql:
                principal = next(it)
                rows = [r for r in rows if r["principal_id"] == principal]
            if "memory_type = %s" in sql:
                mtype = next(it)
                rows = [r for r in rows if r["memory_type"] == mtype]
            if "(created_at, id) < (%s, %s)" in sql:
                created, row_id = next(it), next(it)
                rows = [r for r in rows if (r["created_at"], str(r["id"])) < (created, row_id)]
            limit = next(it)
            rows.sort(key=lambda r: (r["created_at"], str(r["id"])), reverse=True)
            return [self._public(r) for r in rows[:limit]]
        if "ORDER BY created_at" in sql:  # export
            tenant_id, principal_id = params
            rows = [r for r in self.records if r["tenant_id"] == tenant_id and r["principal_id"] == principal_id]
            return [self._public(r) for r in sorted(rows, key=lambda r: r["created_at"])]
        raise AssertionError(f"unexpected fetch_all: {sql}")

    def execute(self, sql, params=()):
        self.statements.append(sql)
        if sql.strip().startswith("INSERT INTO tenant_settings"):
            tenant_id, enabled = params
            self.settings[tenant_id] = enabled
            return 1
        if "DELETE FROM memory_records WHERE tenant_id" in sql:
            tenant_id, principal_id = params
            before = len(self.records)
            self.records = [r for r in self.records
                            if not (r["tenant_id"] == tenant_id and r["principal_id"] == principal_id)]
            return before - len(self.records)
        if "DELETE FROM memory_records WHERE expires_at" in sql:
            now = datetime.now(timezone.utc)
            before = len(self.records)
            self.records = [r for r in self.records if not (r["expires_at"] is not None and r["expires_at"] <= now)]
            return before - len(self.records)
        raise AssertionError(f"unexpected execute: {sql}")

    @staticmethod
    def _public(row: dict) -> dict:
        return {k: v for k, v in row.items() if k != "tenant_id"}


@pytest.fixture
def db() -> FakeDB:
    return FakeDB()


@pytest.fixture
def memory(db) -> MemoryService:
    return MemoryService(db)


def _write(memory, *, principal=ALICE, agent=None, mtype="semantic", content=None, tenant=TENANT, ttl=None,
           provenance=None):
    return memory.write(
        tenant_id=tenant,
        principal_id=principal,
        agent_id=agent,
        memory_type=mtype,
        content=content or {"fact": "the quarterly report is due on friday"},
        provenance=provenance or {"run_id": "r1"},
        ttl_seconds=ttl,
    )


# --- redaction ----------------------------------------------------------------

def test_redact_masks_nested_strings_and_keeps_other_values():
    out = redact({
        "notes": ["mail jane@example.com", {"id": "SSN 123-45-6789"}],
        "count": 3,
        "flag": None,
    })
    assert out == {
        "notes": ["mail [REDACTED_EMAIL]", {"id": "SSN [REDACTED_ID]"}],
        "count": 3,
        "flag": None,
    }


def test_redact_returns_plain_strings_with_no_sensitive_pattern_unchanged():
    assert redact("nothing to hide") == "nothing to hide"


# --- tenant switch -------------------------------------------------------------

def test_memory_is_enabled_by_default_and_can_be_switched_off(memory):
    assert memory.enabled(TENANT) is True
    assert memory.set_enabled(TENANT, False) is False
    assert memory.enabled(TENANT) is False
    assert memory.set_enabled(TENANT, True) is True
    assert memory.enabled(TENANT) is True


def test_switch_is_per_tenant(memory):
    memory.set_enabled(TENANT, False)
    assert memory.enabled(OTHER_TENANT) is True


# --- write ----------------------------------------------------------------------

def test_write_stores_redacted_content_and_provenance(memory, db):
    row = _write(memory, content={"fact": "reach me at jane@example.com"}, provenance={"email": "j@x.io"})
    stored = db.records[0]
    assert stored["content"] == {"fact": "reach me at [REDACTED_EMAIL]"}
    assert stored["provenance"] == {"email": "[REDACTED_EMAIL]"}
    assert row["memory_type"] == "semantic"
    assert row["expires_at"] is None


def test_write_with_ttl_sets_expiry_in_the_future(memory, db):
    before = datetime.now(timezone.utc)
    _write(memory, mtype="short_term", ttl=60)
    expires = db.records[0]["expires_at"]
    assert before + timedelta(seconds=59) <= expires <= datetime.now(timezone.utc) + timedelta(seconds=61)


def test_write_rejects_unknown_memory_type(memory, db):
    with pytest.raises(AppError) as exc:
        _write(memory, mtype="gossip")
    assert exc.value.status_code == 422
    assert db.records == []


def test_write_is_refused_when_tenant_disabled_memory(memory, db):
    memory.set_enabled(TENANT, False)
    with pytest.raises(AppError) as exc:
        _write(memory)
    assert exc.value.status_code == 403
    assert exc.value.code == "MEMORY_DISABLED"
    assert db.records == []


# --- recall ---------------------------------------------------------------------

def test_recall_is_scoped_to_tenant_and_principal(memory):
    _write(memory, principal=ALICE, content={"fact": "alice likes the quarterly report"})
    _write(memory, principal=BOB, content={"fact": "bob likes the quarterly report"})
    _write(memory, principal=ALICE, tenant=OTHER_TENANT, content={"fact": "quarterly report elsewhere"})

    hits = memory.recall(tenant_id=TENANT, principal_id=ALICE, agent_id=None, query="quarterly report")

    assert len(hits) == 1
    assert hits[0]["content"] == {"fact": "alice likes the quarterly report"}
    assert hits[0]["relevance"] == 2


def test_recall_returns_nothing_when_memory_disabled(memory):
    _write(memory, content={"fact": "quarterly report"})
    memory.set_enabled(TENANT, False)
    assert memory.recall(tenant_id=TENANT, principal_id=ALICE, agent_id=None, query="quarterly") == []


def test_recall_respects_agent_scope_and_includes_agent_agnostic_records(memory):
    _write(memory, agent=None, content={"fact": "shared preference quarterly"})
    _write(memory, agent=AGENT_1, content={"fact": "agent one quarterly"})
    _write(memory, agent=AGENT_2, content={"fact": "agent two quarterly"})

    hits = memory.recall(tenant_id=TENANT, principal_id=ALICE, agent_id=AGENT_1, query="quarterly")
    texts = sorted(h["content"]["fact"] for h in hits)
    assert texts == ["agent one quarterly", "shared preference quarterly"]

    no_agent = memory.recall(tenant_id=TENANT, principal_id=ALICE, agent_id=None, query="quarterly")
    assert [h["content"]["fact"] for h in no_agent] == ["shared preference quarterly"]


def test_recall_skips_expired_records(memory, db):
    _write(memory, mtype="short_term", ttl=60, content={"fact": "expiring quarterly note"})
    db.records[0]["expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=1)
    assert memory.recall(tenant_id=TENANT, principal_id=ALICE, agent_id=None, query="quarterly") == []


def test_recall_ranks_by_term_overlap_and_honours_limit(memory):
    _write(memory, content={"fact": "budget"})
    _write(memory, content={"fact": "budget review quarterly"})
    _write(memory, content={"fact": "budget review quarterly plan"})

    hits = memory.recall(tenant_id=TENANT, principal_id=ALICE, agent_id=None,
                         query="budget review quarterly plan", limit=2)

    assert len(hits) == 2
    assert hits[0]["relevance"] == 4
    assert hits[1]["relevance"] == 3


def test_recall_ignores_records_without_any_overlap(memory):
    _write(memory, content={"fact": "unrelated text"})
    assert memory.recall(tenant_id=TENANT, principal_id=ALICE, agent_id=None, query="quarterly") == []


# --- list (keyset pagination) ----------------------------------------------------

def test_list_filters_by_principal_and_type(memory):
    _write(memory, principal=ALICE, mtype="semantic")
    _write(memory, principal=ALICE, mtype="episodic")
    _write(memory, principal=BOB, mtype="semantic")

    out = memory.list(tenant_id=TENANT, principal_id=ALICE, memory_type="semantic", limit=10, cursor=None)

    assert len(out["items"]) == 1
    assert out["items"][0]["principal_id"] == ALICE
    assert out["items"][0]["memory_type"] == "semantic"
    assert out["next_cursor"] is None


def test_list_without_filters_lists_whole_tenant(memory):
    _write(memory, principal=ALICE)
    _write(memory, principal=BOB)
    _write(memory, principal=BOB, tenant=OTHER_TENANT)
    out = memory.list(tenant_id=TENANT, principal_id=None, memory_type=None, limit=10, cursor=None)
    assert len(out["items"]) == 2


def test_list_pages_with_cursor_until_exhausted(memory):
    for i in range(5):
        _write(memory, content={"fact": f"note {i}"})

    first = memory.list(tenant_id=TENANT, principal_id=None, memory_type=None, limit=2, cursor=None)
    assert len(first["items"]) == 2
    assert first["next_cursor"] is not None

    second = memory.list(tenant_id=TENANT, principal_id=None, memory_type=None, limit=2,
                         cursor=first["next_cursor"])
    assert len(second["items"]) == 2
    assert {r["id"] for r in first["items"]}.isdisjoint({r["id"] for r in second["items"]})

    third = memory.list(tenant_id=TENANT, principal_id=None, memory_type=None, limit=2,
                        cursor=second["next_cursor"])
    assert len(third["items"]) == 1
    assert third["next_cursor"] is None


def test_list_clamps_limit_between_one_and_one_hundred(memory):
    _write(memory)
    _write(memory)
    tiny = memory.list(tenant_id=TENANT, principal_id=None, memory_type=None, limit=0, cursor=None)
    assert len(tiny["items"]) == 1
    huge = memory.list(tenant_id=TENANT, principal_id=None, memory_type=None, limit=10_000, cursor=None)
    assert len(huge["items"]) == 2


def test_list_rejects_malformed_cursor(memory):
    with pytest.raises(AppError) as exc:
        memory.list(tenant_id=TENANT, principal_id=None, memory_type=None, limit=5, cursor="not-a-cursor")
    assert exc.value.status_code == 422
    assert exc.value.code == "INVALID_CURSOR"


# --- export, erasure, expiry ------------------------------------------------------

def test_export_returns_only_the_principals_records_in_creation_order(memory):
    _write(memory, principal=ALICE, content={"fact": "first"})
    _write(memory, principal=BOB, content={"fact": "bob"})
    _write(memory, principal=ALICE, content={"fact": "second"})

    exported = memory.export(TENANT, ALICE)

    assert [r["content"]["fact"] for r in exported] == ["first", "second"]


def test_delete_principal_erases_only_that_principal_in_that_tenant(memory, db):
    _write(memory, principal=ALICE)
    _write(memory, principal=ALICE)
    _write(memory, principal=BOB)
    _write(memory, principal=ALICE, tenant=OTHER_TENANT)

    removed = memory.delete_principal(TENANT, ALICE)

    assert removed == 2
    remaining = {(r["tenant_id"], r["principal_id"]) for r in db.records}
    assert remaining == {(TENANT, BOB), (OTHER_TENANT, ALICE)}


def test_purge_expired_removes_only_expired_records(memory, db):
    _write(memory, mtype="short_term", ttl=600)
    _write(memory, mtype="short_term", ttl=600)
    _write(memory)  # never expires
    db.records[0]["expires_at"] = datetime.now(timezone.utc) - timedelta(minutes=1)

    assert memory.purge_expired() == 1
    assert len(db.records) == 2
    assert all(r["expires_at"] is None or r["expires_at"] > datetime.now(timezone.utc) for r in db.records)


def test_service_module_exposes_the_memory_types():
    assert svc.MEMORY_TYPES == ("short_term", "episodic", "semantic", "procedural")

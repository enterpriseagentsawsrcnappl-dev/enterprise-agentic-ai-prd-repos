"""Unit tests for the ticketing MCP server functions (demo backend, in memory, tenant scoped)."""

from __future__ import annotations

import json

import pytest

from agentic.mcp.servers import ticket_server as ts

SEED = [
    {"id": "TKT-0001", "title": "VPN drops every hour", "description": "remote users lose tunnel",
     "status": "open", "priority": "high"},
    {"id": "TKT-0002", "title": "Printer jam floor 3", "description": "tray two", "status": "closed",
     "priority": "low"},
]


@pytest.fixture(autouse=True)
def _isolated_store(tmp_path, monkeypatch):
    sample = tmp_path / "tickets.json"
    sample.write_text(json.dumps(SEED))
    monkeypatch.setattr(ts, "_SAMPLE", sample)
    monkeypatch.setattr(ts, "_store", {})
    return sample


TENANT = {"tenant_id": "tenant-a"}
OTHER = {"tenant_id": "tenant-b"}


# --- context -----------------------------------------------------------------------

@pytest.mark.parametrize("context", [None, {}, {"user_id": "u"}])
def test_every_ticket_tool_requires_platform_context(context):
    with pytest.raises(ValueError, match="platform context"):
        ts.tickets_search("vpn", context=context)
    with pytest.raises(ValueError, match="platform context"):
        ts.tickets_create("New printer ticket", "low", context=context)
    with pytest.raises(ValueError, match="platform context"):
        ts.tickets_notify("TKT-0001", "a@b.example", "hello there", context=context)


# --- search -------------------------------------------------------------------------

def test_search_matches_words_in_title_or_description_and_projects_fields():
    out = ts.tickets_search("tunnel", context=TENANT)
    assert out == {"tickets": [{"id": "TKT-0001", "title": "VPN drops every hour", "status": "open",
                                "priority": "high"}]}


def test_search_ignores_words_of_two_characters_or_less():
    # "to" and "of" are too short to count; with no usable words every ticket matches
    out = ts.tickets_search("to of", context=TENANT)
    assert len(out["tickets"]) == 2


def test_search_filters_by_status():
    out = ts.tickets_search("printer", status="open", context=TENANT)
    assert out["tickets"] == []
    out = ts.tickets_search("printer", status="closed", context=TENANT)
    assert [t["id"] for t in out["tickets"]] == ["TKT-0002"]


def test_search_with_no_words_returns_the_whole_tenant_list():
    out = ts.tickets_search("", context=TENANT)
    assert len(out["tickets"]) == 2


def test_search_returns_at_most_ten_results():
    ts._store["tenant-a"] = [dict(SEED[0], id=f"TKT-{n:04d}") for n in range(15)]
    out = ts.tickets_search("vpn", context=TENANT)
    assert len(out["tickets"]) == 10


def test_search_is_scoped_to_the_callers_tenant():
    ts.tickets_create("Quarterly budget review", "medium", context=OTHER)
    assert ts.tickets_search("budget", context=TENANT) == {"tickets": []}
    assert len(ts.tickets_search("budget", context=OTHER)["tickets"]) == 1


# --- create -------------------------------------------------------------------------

def test_create_returns_new_open_ticket_and_stores_it_for_the_tenant():
    out = ts.tickets_create("New printer ticket", "high", description="floor 3", context=TENANT)
    ticket = out["ticket"]
    assert ticket["title"] == "New printer ticket"
    assert ticket["status"] == "open"
    assert ticket["priority"] == "high"
    assert ticket["id"].startswith("TKT-")
    assert "description" not in ticket  # the response is a projection, not the stored record
    assert any(t["id"] == ticket["id"] for t in ts._store["tenant-a"])


def test_created_ticket_ids_are_unique():
    first = ts.tickets_create("First printer ticket", "low", context=TENANT)["ticket"]["id"]
    second = ts.tickets_create("Second printer ticket", "low", context=TENANT)["ticket"]["id"]
    assert first != second


def test_created_ticket_is_searchable_afterwards():
    ts.tickets_create("Badge reader broken", "medium", description="lobby", context=TENANT)
    hits = ts.tickets_search("badge", context=TENANT)["tickets"]
    assert [h["title"] for h in hits] == ["Badge reader broken"]


# --- notify -------------------------------------------------------------------------

def test_notify_records_delivery_without_sending_and_reports_recipient_domain_only():
    out = ts.tickets_notify("TKT-0001", "jane@partner.example", "Your issue is fixed", context=TENANT)
    assert out == {"delivery": {"status": "queued_demo", "recipient_domain": "partner.example"}}


def test_notify_refuses_tickets_outside_the_callers_tenant():
    own = ts.tickets_create("Tenant A only ticket", "low", context=TENANT)["ticket"]["id"]
    with pytest.raises(ValueError, match="not found in caller tenant"):
        ts.tickets_notify(own, "jane@partner.example", "Your issue is fixed", context=OTHER)


def test_notify_refuses_unknown_ticket():
    with pytest.raises(ValueError, match="not found"):
        ts.tickets_notify("TKT-9999", "jane@partner.example", "Your issue is fixed", context=TENANT)


# --- tenant data loading -----------------------------------------------------------------

def test_missing_sample_file_seeds_an_empty_tenant(tmp_path, monkeypatch):
    monkeypatch.setattr(ts, "_SAMPLE", tmp_path / "absent.json")
    assert ts.tickets_search("anything", context=TENANT) == {"tickets": []}


def test_tenant_store_is_seeded_once_and_then_reused():
    first = ts._tenant_tickets("tenant-a")
    first.append({"id": "TKT-7777", "title": "added", "status": "open", "priority": "low"})
    assert ts._tenant_tickets("tenant-a") is first
    assert len(ts._tenant_tickets("tenant-a")) == len(SEED) + 1

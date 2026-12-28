"""Ticketing MCP server (server name: ticketing-mcp).

A demo stand-in for an enterprise service desk (ServiceNow/Jira-style). Data is held in
memory and seeded from samples/tickets.json. Created tickets and notifications are
per-process and reset on restart; production would call the real system through an
approved connector with its own credentials from Key Vault.

Run standalone over stdio:  python -m agentic.mcp.servers.ticket_server
"""

from __future__ import annotations

import itertools
import json
import threading
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("ticketing-mcp")

_SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "tickets.json"
_lock = threading.Lock()
_counter = itertools.count(1001)
_store: dict[str, list[dict[str, Any]]] = {}  # tenant_id -> tickets


def _tenant_tickets(tenant_id: str) -> list[dict[str, Any]]:
    with _lock:
        if tenant_id not in _store:
            seed = json.loads(_SAMPLE.read_text()) if _SAMPLE.exists() else []
            _store[tenant_id] = [dict(t, tenant_id=tenant_id) for t in seed]
        return _store[tenant_id]


def _require_context(context: dict[str, Any] | None) -> str:
    if not context or "tenant_id" not in context:
        raise ValueError("ticketing tools require platform context")
    return str(context["tenant_id"])


@mcp.tool(name="tickets.search")
def tickets_search(query: str, status: str = "any", context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Search tickets in the caller's tenant by words in title or description."""
    tenant = _require_context(context)
    words = [w.lower() for w in query.split() if len(w) > 2]
    results = []
    for ticket in _tenant_tickets(tenant):
        if status != "any" and ticket["status"] != status:
            continue
        haystack = f"{ticket['title']} {ticket.get('description', '')}".lower()
        if not words or any(w in haystack for w in words):
            results.append({k: ticket[k] for k in ("id", "title", "status", "priority") if k in ticket})
    return {"tickets": results[:10]}


@mcp.tool(name="tickets.create")
def tickets_create(title: str, priority: str, description: str = "", context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Create a ticket. Executed only after a human approval gate."""
    tenant = _require_context(context)
    with _lock:
        ticket_id = f"TKT-{next(_counter)}"
    ticket = {"id": ticket_id, "title": title, "description": description, "status": "open",
              "priority": priority, "tenant_id": tenant}
    _tenant_tickets(tenant).append(ticket)
    return {"ticket": {k: ticket[k] for k in ("id", "title", "status", "priority")}}


@mcp.tool(name="tickets.notify_stakeholder")
def tickets_notify(ticket_id: str, recipient: str, message: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Notify an external stakeholder. Demo: records the delivery, sends nothing."""
    tenant = _require_context(context)
    exists = any(t["id"] == ticket_id for t in _tenant_tickets(tenant))
    if not exists:
        raise ValueError("ticket not found in caller tenant")
    return {"delivery": {"status": "queued_demo", "recipient_domain": recipient.split("@")[-1]}}


if __name__ == "__main__":
    mcp.run()

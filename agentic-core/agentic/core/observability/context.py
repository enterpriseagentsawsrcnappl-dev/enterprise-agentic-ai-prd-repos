"""Request-scoped correlation context (trace, tenant, actor)."""

from __future__ import annotations

import uuid
from contextvars import ContextVar

_trace_id: ContextVar[str] = ContextVar("trace_id", default="")
_tenant_id: ContextVar[str] = ContextVar("tenant_id", default="")
_actor_id: ContextVar[str] = ContextVar("actor_id", default="")


def new_trace_id(incoming_traceparent: str | None = None) -> str:
    """Use the W3C trace id from a `traceparent` header when present, else mint one."""
    if incoming_traceparent:
        parts = incoming_traceparent.split("-")
        if len(parts) == 4 and len(parts[1]) == 32:
            return parts[1]
    return uuid.uuid4().hex


def set_trace_id(value: str) -> None:
    _trace_id.set(value)


def current_trace_id() -> str:
    return _trace_id.get()


def set_tenant(tenant_id: str) -> None:
    _tenant_id.set(tenant_id)


def current_tenant() -> str:
    return _tenant_id.get()


def set_actor(actor_id: str) -> None:
    _actor_id.set(actor_id)


def current_actor() -> str:
    return _actor_id.get()

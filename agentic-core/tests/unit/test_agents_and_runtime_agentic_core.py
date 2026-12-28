from datetime import datetime, timezone
from uuid import uuid4
import pytest

from agentic.agent_sdk.contracts import RunContext
from agentic.core.pagination import decode_cursor, encode_cursor
from agentic.core.errors import AppError


def _ctx(**kw):
    base = dict(tenant_id="t", actor_id="u", roles=(), permissions=frozenset(),
                allowed_classifications=("internal",), trace_id="x", token_budget=100)
    base.update(kw)
    return RunContext(**base)


def test_cursor_roundtrip_and_rejects_garbage():
    when = datetime(2026, 12, 1, tzinfo=timezone.utc)
    rid = str(uuid4())
    got_time, got_id = decode_cursor(encode_cursor(when, rid))
    assert got_time == when and got_id == rid
    with pytest.raises(AppError):
        decode_cursor("not-a-cursor")


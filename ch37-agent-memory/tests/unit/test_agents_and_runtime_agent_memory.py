from agentic.agent_sdk.contracts import RunContext
from agentic.memory.service import redact


def _ctx(**kw):
    base = dict(tenant_id="t", actor_id="u", roles=(), permissions=frozenset(),
                allowed_classifications=("internal",), trace_id="x", token_budget=100)
    base.update(kw)
    return RunContext(**base)


def test_memory_redaction_removes_national_ids_and_emails():
    out = redact({"fact": "Contact jane@example.com, SSN 123-45-6789"})
    assert "jane@example.com" not in out["fact"] and "123-45-6789" not in out["fact"]


"""Role-based permissions (RBAC). Coarse API gates; OPA adds attribute-based checks per tool and data action."""

from __future__ import annotations

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "platform_admin": frozenset({
        "agents:read", "agents:write", "agents:submit", "agents:approve",
        "runs:create", "runs:read", "runs:cancel", "approvals:decide",
        "knowledge:read", "knowledge:write",
        "tools:read", "tools:manage", "tools:invoke",
        "policies:read", "memory:read", "memory:write", "connectors:manage",
        "evaluations:run", "observability:read", "governance:read", "tenants:manage",
    }),
    "agent_developer": frozenset({
        "agents:read", "agents:write", "agents:submit",
        "runs:create", "runs:read", "runs:cancel",
        "knowledge:read", "knowledge:write",
        "tools:read", "tools:invoke", "memory:read",
        "evaluations:run", "observability:read",
    }),
    "security_admin": frozenset({
        "agents:read", "agents:approve", "approvals:decide",
        "runs:read", "knowledge:read", "tools:read", "tools:manage",
        "policies:read", "memory:read", "memory:write", "connectors:manage",
        "observability:read", "governance:read",
    }),
    "business_user": frozenset({
        "agents:read", "runs:create", "runs:read", "runs:cancel",
        "approvals:decide", "knowledge:read", "memory:read",
    }),
    "sre": frozenset({
        "agents:read", "runs:read", "tools:read", "observability:read", "governance:read",
    }),
}

# Highest data classification each role may read through retrieval (ACL filter).
ROLE_CLEARANCE: dict[str, str] = {
    "platform_admin": "restricted",
    "security_admin": "restricted",
    "agent_developer": "confidential",
    "business_user": "internal",
    "sre": "internal",
}

_CLASSIFICATION_RANK = {"public": 0, "internal": 1, "confidential": 2, "restricted": 3}


def permissions_for(roles: list[str] | tuple[str, ...]) -> frozenset[str]:
    out: set[str] = set()
    for role in roles:
        out |= ROLE_PERMISSIONS.get(role, frozenset())
    return frozenset(out)


def allowed_classifications(roles: list[str] | tuple[str, ...]) -> list[str]:
    """Classifications a principal may retrieve, derived from the most privileged role they hold."""
    best = max((_CLASSIFICATION_RANK[ROLE_CLEARANCE[r]] for r in roles if r in ROLE_CLEARANCE), default=0)
    return [name for name, rank in _CLASSIFICATION_RANK.items() if rank <= best]

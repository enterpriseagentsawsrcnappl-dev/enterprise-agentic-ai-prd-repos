"""Policy decision point (PRD-010): OPA over HTTP with fail-closed semantics.

If OPA cannot answer within the timeout, or answers with an unexpected shape, the
decision is DENY with reason `policy_unavailable`. Read-only tools are not exempt:
the PRD requires denial "when policy decision is deny or unavailable".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from agentic.core.observability.logging import get_logger

log = get_logger(__name__)


@dataclass(frozen=True)
class PolicyDecision:
    allow: bool
    reasons: tuple[str, ...]
    policy_version: str
    source: str = "opa"  # opa | unavailable

    @property
    def decision(self) -> str:
        return "allow" if self.allow else "deny"

    def as_dict(self) -> dict[str, Any]:
        return {"decision": self.decision, "policy_version": self.policy_version,
                "reasons": list(self.reasons), "source": self.source}


class PolicyDecisionPoint(Protocol):
    def decide(self, policy_input: dict[str, Any]) -> PolicyDecision: ...


@dataclass
class OpaPolicyDecisionPoint:
    base_url: str
    timeout_s: float = 1.0
    path: str = "/v1/data/platform/authz/result"
    _client: httpx.Client | None = field(default=None, repr=False)

    def _http(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(base_url=self.base_url, timeout=self.timeout_s)
        return self._client

    def decide(self, policy_input: dict[str, Any]) -> PolicyDecision:
        try:
            response = self._http().post(self.path, json={"input": policy_input})
            response.raise_for_status()
            result = response.json().get("result")
            if not isinstance(result, dict) or not isinstance(result.get("allow"), bool):
                raise ValueError("unexpected OPA response shape")
            return PolicyDecision(
                allow=result["allow"],
                reasons=tuple(result.get("reasons", [])),
                policy_version=str(result.get("policy_version", "unknown")),
            )
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("policy decision point unavailable: %s", type(exc).__name__)
            return PolicyDecision(False, ("policy_unavailable",), "unknown", source="unavailable")

    def health(self) -> bool:
        try:
            return self._http().get("/health").status_code == 200
        except httpx.HTTPError:
            return False


def tool_policy_input(
    *,
    action: str,
    tenant_id: str,
    user_id: str,
    roles: tuple[str, ...] | list[str],
    permissions: frozenset[str] | set[str],
    allowed_classifications: list[str] | tuple[str, ...],
    tool: dict[str, Any] | None = None,
    approved: bool = False,
    classification: str | None = None,
) -> dict[str, Any]:
    resource: dict[str, Any] = {"type": "tool"} if tool is not None else {"type": "document"}
    if tool is not None:
        resource.update({
            "id": tool["name"],
            "tenant_id": tool["tenant_id"],
            "risk": tool["risk"],
            "required_permissions": list(tool["required_permissions"]),
            "enabled": tool["enabled"],
            "trust_level": tool["trust_level"],
        })
    if classification is not None:
        resource["classification"] = classification
        resource["tenant_id"] = tenant_id
    return {
        "action": action,
        "subject": {
            "user_id": user_id,
            "tenant_id": tenant_id,
            "roles": list(roles),
            "permissions": sorted(permissions),
        },
        "resource": resource,
        "context": {"approved": approved, "allowed_classifications": list(allowed_classifications)},
    }

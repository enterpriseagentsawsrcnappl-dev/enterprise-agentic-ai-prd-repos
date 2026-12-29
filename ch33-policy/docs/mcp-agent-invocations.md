# Policy decision call path (no MCP or agent invocation in this chapter)

This chapter has no MCP tool and no agent, so it has no MCP invocation of its own. The closest call path is the policy decision that ch26's `ToolGateway.invoke` requests before running a tool, including the approval rule that Rego applies to side-effecting tools. The sequence shows the approval-required outcome for a `tool.invoke` action.

```mermaid
sequenceDiagram
  participant Agent as "Agent graph node in ch26"
  participant GW as "ToolGateway invoke"
  participant PDP as "OpaPolicyDecisionPoint"
  participant Rego as "platform.authz rules"
  Agent->>GW: invoke knowledge.search or tickets.create
  GW->>PDP: decide tool.invoke input with approved flag
  PDP->>Rego: evaluate deny reasons
  Rego-->>PDP: allow false and approval_required for side-effect risk
  PDP-->>GW: PolicyDecision deny with reasons
  GW-->>Agent: status approval_required and nothing executed
```

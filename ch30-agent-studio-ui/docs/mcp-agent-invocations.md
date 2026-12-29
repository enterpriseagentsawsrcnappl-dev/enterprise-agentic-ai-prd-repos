# Approval decision call path (no MCP or agent invocation in this chapter)

This chapter has no MCP tool and no agent, so the UI never invokes a tool directly. The closest call path is the Approvals page, which lists pending approvals and posts a decision to the platform API. The platform then resumes the paused run, which is where the agent and the tool gateway act.

```mermaid
sequenceDiagram
  participant Ap as "ApprovalsPage"
  participant Api as "api client api"
  participant Plat as "Platform API approvals route ch26"
  participant Run as "AgentRuntime resume ch26"
  Ap->>Api: GET v1 approvals status pending
  Api->>Plat: list request needs approvals decide permission
  Plat-->>Ap: items with tool name risk and expiry
  Ap->>Api: POST v1 approvals id decision with approve or reject and reason
  Api->>Plat: decision request
  Plat->>Plat: 403 when the caller requested this approval
  Plat->>Run: resume run with decision if status is waiting_approval
  Plat-->>Ap: updated approval
  Ap->>Ap: toast and reload list
```

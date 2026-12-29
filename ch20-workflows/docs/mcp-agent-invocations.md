# MCP agent invocations from the workflow agent

The workflow calls tickets.search as a read-only lookup with approved set to false. Side-effecting tools, tickets.create and tickets.notify_stakeholder, are only invoked after the approval gate returns an approved row, and then with approved set to true so the policy engine sees the human decision. If the policy returns only an approval_required reason, the gateway reports that status instead of running the tool.

```mermaid
sequenceDiagram
  participant WG as "workflow graph"
  participant TG as "ToolGateway"
  participant PDP as "PolicyDecisionPoint OPA"
  participant TP as "InProcessTransport"
  participant AP as "ApprovalService"
  WG->>TG: invoke tickets.search with approved false
  TG->>PDP: decide tool.invoke
  PDP-->>TG: allow
  TG->>TP: call ticket function
  TP-->>TG: output
  TG-->>WG: ToolOutcome succeeded
  WG->>AP: get_or_create gate for tickets.create
  AP-->>WG: approval row with status
  alt status is approved
    WG->>TG: invoke tickets.create with approved true
    TG->>PDP: decide tool.invoke with approved true
    alt policy reasons only approval_required
      TG-->>WG: ToolOutcome approval_required
    else allow
      TG->>TP: call ticket function
      TG-->>WG: ToolOutcome succeeded
    end
  else pending, rejected or expired
    WG->>WG: execute returns rejected result, no tool call
  end
```

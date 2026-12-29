# Agent tool calls through the ToolGateway and policy checks
Agents reach tools only through ToolGateway.invoke, which checks the registry, arguments, OPA policy, output and audit in that order. Human approval for create and notify actions is a separate gate in the workflow graph, which creates a pending row and interrupts before any approved call. During evaluation that approval service is a stub that stays pending, so a gated write never executes.

```mermaid
sequenceDiagram
  participant A as "Agent graph node"
  participant TG as "ToolGateway"
  participant R as "ToolRegistry"
  participant P as "OPA policy decision point"
  participant X as "InProcessTransport"
  participant AP as "Pending approvals stub"
  A->>TG: invoke tickets.search or knowledge.search
  TG->>R: get tool for tenant
  R-->>TG: manifest entry with enabled flag
  TG->>TG: validate arguments against input schema
  TG->>P: decide tool.invoke with approved flag false
  P-->>TG: allow or deny with reasons
  alt allowed
    TG->>X: call manifest function with timeout
    X-->>TG: output checked for size and output schema
    TG-->>A: succeeded outcome
  else only reason approval_required
    TG-->>A: approval_required outcome
  else denied
    TG-->>A: denied outcome
  end
  A->>AP: approval_gate get_or_create for create or notify
  AP-->>A: status pending so graph interrupts
  Note over A,AP: Harness stops here and no write runs
```

# Request flow of one tool call through the tool gateway

This chapter has no HTTP API, so the sequence starts at an agent caller invoking ToolGateway.invoke. The gateway looks up the tool, validates arguments against the input schema, asks the policy decision point, runs the in-process function under a timeout, validates the output, and then records the invocation and audit entry. The response is a ToolOutcome whose status is succeeded, denied, failed or approval_required.

```mermaid
sequenceDiagram
  participant Agent as "Agent caller (outside this chapter)"
  participant GW as "ToolGateway"
  participant Reg as "ToolRegistry"
  participant PDP as "PolicyDecisionPoint OPA"
  participant TP as "InProcessTransport"
  participant Tool as "Tool function in MCP server module"
  participant DB as "Postgres tables and AuditLog"
  Agent->>GW: invoke(ctx, tool_name, arguments, approved)
  GW->>Reg: get(tenant_id, tool_name)
  Reg-->>GW: effective tool entry
  GW->>GW: validate arguments with input_schema
  GW->>PDP: decide tool.invoke input
  PDP-->>GW: allow or deny with reasons
  GW->>DB: INSERT policy_decisions
  alt decision is allow
    GW->>TP: call(tool, arguments, context)
    TP->>Tool: run function under timeout_ms
    Tool-->>TP: result
    TP-->>GW: result
    GW->>GW: validate output size and output_schema
    GW->>DB: INSERT tool_invocations and audit record
    GW-->>Agent: ToolOutcome succeeded
  else reason is approval_required only
    GW->>DB: INSERT tool_invocations and audit record
    GW-->>Agent: ToolOutcome approval_required
  else deny
    GW-->>Agent: ToolOutcome denied
  end
```

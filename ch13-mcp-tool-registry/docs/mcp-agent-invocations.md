# MCP agent invocations through the tool gateway

An agent discovers tools through ToolGateway.discover, which returns only enabled tools in its configuration that policy allows. It then invokes a tool through ToolGateway.invoke, and the policy decision point returns allow, deny or approval_required. A side-effecting tool that returns approval_required is only run on a later call with approved set to true, which comes from a human decision made in the agent hub of chapter 17.

```mermaid
sequenceDiagram
  participant Agent as "Agent caller"
  participant GW as "ToolGateway"
  participant PDP as "PolicyDecisionPoint OPA"
  participant Srv as "In-process MCP server function"
  participant Human as "Human approver (agent hub in ch17)"
  Agent->>GW: discover(ctx, tool_names)
  GW->>PDP: decide tool.discover per enabled tool
  PDP-->>GW: allow for visible tools
  GW-->>Agent: name, version, risk, description
  Agent->>GW: invoke(ctx, tickets.create, arguments, approved false)
  GW->>PDP: decide tool.invoke with approved false
  PDP-->>GW: deny with approval_required
  GW-->>Agent: ToolOutcome approval_required
  Human->>Human: approve request
  Agent->>GW: invoke(ctx, tickets.create, arguments, approved true)
  GW->>PDP: decide tool.invoke with approved true
  PDP-->>GW: allow
  GW->>Srv: call function with context injected
  Srv-->>GW: output validated against output_schema
  GW-->>Agent: ToolOutcome succeeded
```

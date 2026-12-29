# Knowledge tool call from an agent node through the ToolGateway

This sequence shows how a template node such as `research` or `knowledge` calls the `knowledge.search` MCP tool. The gateway checks the registry and the arguments, asks the policy engine for a decision, runs the in-process tool under a timeout, validates the output, and records the invocation and an audit entry. A side-effecting tool stops at `approval_required` until a human decision exists.

```mermaid
sequenceDiagram
  participant N as "Agent graph node"
  participant GW as "ToolGateway invoke"
  participant REG as "ToolRegistry get"
  participant OPA as "OpaPolicyDecisionPoint decide"
  participant TR as "InProcessTransport"
  participant KS as "knowledge_server knowledge_search"
  participant DB as "PostgreSQL"
  participant AU as "AuditLog"
  N->>GW: invoke knowledge.search arguments
  GW->>REG: get tenant name with tool_states applied
  REG-->>GW: manifest entry and enabled flag
  GW->>GW: validate arguments against input_schema
  GW->>OPA: decide tool.invoke input
  OPA-->>GW: allow reasons policy_version
  GW->>DB: insert policy_decisions
  alt denied or approval needed for side effects
    GW-->>N: denied or approval_required with nothing executed
  else allowed
    GW->>TR: call with timeout_ms and inject context
    TR->>KS: knowledge_search with tenant and roles
    KS-->>TR: hits
    TR-->>GW: output
    GW->>GW: validate output size and output_schema
    GW->>DB: insert tool_invocations
    GW->>AU: record tool succeeded
    GW-->>N: ToolOutcome succeeded
  end
```

# MCP agent invocations from the research and knowledge agents

Every knowledge lookup in the research and knowledge templates goes through ToolGateway.invoke, not directly to the search service. The gateway applies registry enablement, argument schema checks, the OPA policy decision, a timeout, and output validation before results reach the model. The knowledge.search tool is read-only, so this chapter has no approval gate on its path; the Strands tool wrapper uses the same gateway call.

```mermaid
sequenceDiagram
  participant Node as "retrieve in common.py"
  participant TG as "ToolGateway"
  participant Reg as "ToolRegistry"
  participant PDP as "PolicyDecisionPoint OPA"
  participant TP as "InProcessTransport"
  participant KS as "knowledge_search via bound KnowledgeService"
  participant DB as "tool_invocations and audit"
  Node->>TG: invoke knowledge.search with collection_id, query, top_k
  TG->>Reg: get effective tool for tenant
  TG->>TG: validate arguments with input_schema
  TG->>PDP: decide tool.invoke with approved false
  PDP-->>TG: allow
  TG->>TP: call with tenant context injected
  TP->>KS: search under timeout
  KS-->>TP: hits
  TP-->>TG: output
  TG->>TG: validate output size and schema
  TG->>DB: INSERT tool_invocations and audit record
  TG-->>Node: ToolOutcome succeeded with hits
  Node->>Node: merge hits and emit knowledge.retrieved
```

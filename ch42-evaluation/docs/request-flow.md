# Evaluation case request flow
This repo has no API routes, so the diagram follows one golden case from run_suite through a template graph and back to scoring. The agent's knowledge call goes through the ToolGateway, which records the decision and audit entry before returning. The graph's output is scored against the five metrics and folded into the suite report.

```mermaid
sequenceDiagram
  participant H as "run_suite harness"
  participant G as "Template graph"
  participant TG as "ToolGateway"
  participant OPA as "OPA policy decision point"
  participant T as "In-process tool module"
  participant DB as "Database and audit log"
  participant L as "LLMGateway"
  H->>G: invoke with question and in-memory checkpointer
  G->>TG: invoke knowledge.search with query and collection
  TG->>TG: registry lookup and JSON Schema check
  TG->>OPA: decide tool.invoke input
  OPA-->>TG: allow or deny with reasons
  TG->>DB: insert policy_decisions row
  TG->>T: call function from manifest module with timeout
  T-->>TG: hits
  TG->>DB: insert tool_invocations and audit event
  TG-->>G: ToolOutcome succeeded with hits
  G->>L: invoke with untrusted_context blocks
  L-->>G: cited answer from offline or Azure model
  G-->>H: output with answer citations grounded
  H->>H: score five metrics and gate case
```

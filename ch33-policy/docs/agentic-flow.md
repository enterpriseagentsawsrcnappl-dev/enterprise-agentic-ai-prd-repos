# Main control flow of the policy decision client (library, not an agent)

This state diagram shows the control flow inside `OpaPolicyDecisionPoint.decide`, which is the only logic this chapter executes at run time. The Rego rules run inside OPA and produce the reasons list, and the client turns a missing or malformed answer into a denial. The allow path is reached only when OPA reports no deny reasons.

```mermaid
stateDiagram-v2
  [*] --> QueryOPA : decide gets input from tool_policy_input and POSTs to v1 data platform authz result
  QueryOPA --> ShapeCheck : HTTP 200 with JSON
  QueryOPA --> Unavailable : timeout or HTTP error
  ShapeCheck --> Allowed : result allow is true
  ShapeCheck --> Denied : result allow is false with reasons
  ShapeCheck --> Unavailable : result missing or allow not boolean
  Unavailable --> Denied : deny with reason policy_unavailable
  Allowed --> [*]
  Denied --> [*]
```

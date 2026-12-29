# Request flow of one tool policy decision

This sequence shows one decision for a tool call, from the gateway that builds the input to the decision it receives back. This chapter has no HTTP API of its own, so the caller is a library call from the platform's tool gateway. The client returns a deny with reason `policy_unavailable` when OPA times out, returns an error, or returns an unexpected shape.

```mermaid
sequenceDiagram
  participant GW as "Caller ToolGateway in ch26"
  participant In as "tool_policy_input"
  participant PDP as "OpaPolicyDecisionPoint"
  participant OPA as "OPA server"
  GW->>In: action tenant user roles permissions tool approved
  In-->>GW: input with subject resource and context
  GW->>PDP: decide input
  PDP->>OPA: POST v1 data platform authz result with input
  alt OPA answers with a boolean allow
    OPA-->>PDP: result allow reasons policy_version
    PDP-->>GW: PolicyDecision source opa
  else timeout or HTTP error or bad shape
    PDP-->>GW: PolicyDecision deny policy_unavailable source unavailable
  end
  GW->>GW: record decision and continue or stop
```

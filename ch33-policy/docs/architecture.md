# Policy decision architecture

This diagram shows the policy client in `pdp.py` and the OPA server that evaluates the `platform.authz` Rego bundle. The caller builds the decision input with tool_policy_input, the client sends it over HTTP, and returns a `PolicyDecision`, failing closed when OPA is unreachable. The OPA server runs as a local stand-in in Docker Compose and as a sidecar in the Azure deployment described in ch29.

```mermaid
flowchart LR
  GW["ToolGateway in ch26 and policy simulate route"] --> Input["tool_policy_input builds input"]
  Input --> Client["OpaPolicyDecisionPoint decide in pdp.py"]
  Client --> Http["httpx POST v1 data platform authz result"]
  Http --> OPA["OPA server local stand-in in Compose or Azure sidecar"]
  OPA --> Rego["platform.authz authz.rego deny_reasons and allow"]
  Rego --> OPA
  Client --> Decision["PolicyDecision allow reasons policy_version source"]
  Client --> Fail["policy_unavailable deny when OPA fails"]
  Client --> Health["health GET health"]
  Image["Dockerfile.opa bakes in authz.rego only"] --> OPA
  Tests["authz_test.rego run in CI only"] -.-> Rego
```

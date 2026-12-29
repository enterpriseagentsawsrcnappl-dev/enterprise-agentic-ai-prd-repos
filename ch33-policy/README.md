# ch33-policy

**Book chapter 33: Tool Security, MCP Security and Runtime Enforcement.** OPA decision client (fails closed when OPA is unavailable) and the Rego policy with its tests.

## Architecture and flow diagrams

### Architecture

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

Source: [`docs/architecture.md`](docs/architecture.md)

### Request flow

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

Source: [`docs/request-flow.md`](docs/request-flow.md)

### Agentic flow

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

Source: [`docs/agentic-flow.md`](docs/agentic-flow.md)

### MCP and agent invocations

```mermaid
sequenceDiagram
  participant Agent as "Agent graph node in ch26"
  participant GW as "ToolGateway invoke"
  participant PDP as "OpaPolicyDecisionPoint"
  participant Rego as "platform.authz rules"
  Agent->>GW: invoke knowledge.search or tickets.create
  GW->>PDP: decide tool.invoke input with approved flag
  PDP->>Rego: evaluate deny reasons
  Rego-->>PDP: allow false and approval_required for side-effect risk
  PDP-->>GW: PolicyDecision deny with reasons
  GW-->>Agent: status approval_required and nothing executed
```

Source: [`docs/mcp-agent-invocations.md`](docs/mcp-agent-invocations.md)

## Contents

| File | Purpose |
|---|---|
| `agentic/policy/pdp.py` | Policy decision point: OPA over HTTP with fail-closed semantics. |

## Shared package

`agentic-core` is the only shared package. This repo has no other chapter dependency.

## Third-party dependencies (pinned)

- `httpx==0.29.0`

## Install

This repo installs on its own, with `agentic-core` alongside it. Run from the monorepo root folder:

```bash
pip install -e agentic-core
pip install -e ch33-policy
```

## Tests

24 unit tests in `tests/unit/`.

```bash
cd ch33-policy
pytest tests/unit
pytest tests/unit --cov=agentic --cov-report=term-missing   # line coverage
```

## Namespace

Python namespace `agentic.*` (PEP 420). This repo ships the modules under its own `agentic/` subpackage, plus the bundled copies listed above.

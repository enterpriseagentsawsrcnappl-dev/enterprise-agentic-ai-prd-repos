# ch57-reference-apps

**Book chapter 57: Building the EAIP Reference Implementation on AWS.** Reference application catalogue: threat model, architecture, eval suite and runbook for each app.

## Architecture and flow diagrams

### Architecture

```mermaid
flowchart TD
  Catalog["REFERENCE_APPS in agentic/reference/catalog.py"] --> Apps["three app records research workflow knowledge"]
  Apps --> Template["template name research workflow or knowledge"]
  Apps --> Suite["eval_suite name"]
  Apps --> Runbook["runbook steps as text"]
  Suite --> Datasets[("evals/datasets JSON files")]
  Template --> Templates["agent templates in chapter 42 TEMPLATES"]
  Datasets --> Harness["golden-set harness in chapter 42"]
  Templates --> Harness
  Apps --> Platform["platform API reading the catalogue outside this repo"]
```

Source: [`docs/architecture.md`](docs/architecture.md)

### Request flow

```mermaid
sequenceDiagram
  participant C as "Consumer such as platform API"
  participant K as "REFERENCE_APPS list"
  participant D as "evals/datasets JSON"
  C->>K: find app where id equals requested id
  K-->>C: record with template threat_model architecture eval_suite runbook
  C->>D: open file named after eval_suite
  D-->>C: suite name template description gate and cases
  C-->>C: check suite template matches app template
```

Source: [`docs/request-flow.md`](docs/request-flow.md)

### Agentic flow

```mermaid
stateDiagram-v2
  state "Module loaded with three records" as Loaded
  state "Select record by id" as Select
  state "Read template and eval suite keys" as Read
  [*] --> Loaded : import catalog
  Loaded --> Select : consumer asks for id
  Select --> NotFound : no matching id
  Select --> Read : id matches
  Read --> [*] : record returned for display or eval
  NotFound --> [*]
```

Source: [`docs/agentic-flow.md`](docs/agentic-flow.md)

### MCP and agent invocations

```mermaid
sequenceDiagram
  participant C as "Consumer"
  participant K as "REFERENCE_APPS record"
  participant T as "Template registry in chapter 42"
  participant G as "ToolGateway in chapter 42"
  C->>K: read template and architecture text
  K-->>C: template name such as workflow
  C->>T: resolve template name
  T-->>C: graph builder for that template
  Note over C,G: tools such as tickets.create run only through ToolGateway.invoke
```

Source: [`docs/mcp-agent-invocations.md`](docs/mcp-agent-invocations.md)

## Contents

| File | Purpose |
|---|---|
| `agentic/reference/catalog.py` | Reference application catalogue. |

## Shared package

`agentic-core` is the only shared package. This repo has no other chapter dependency.

## Install

This repo installs on its own, with `agentic-core` alongside it. Run from the monorepo root folder:

```bash
pip install -e agentic-core
pip install -e ch57-reference-apps
```

## Tests

13 unit tests in `tests/unit/`.

```bash
cd ch57-reference-apps
pytest tests/unit
pytest tests/unit --cov=agentic --cov-report=term-missing   # line coverage
```

## Namespace

Python namespace `agentic.*` (PEP 420). This repo ships the modules under its own `agentic/` subpackage, plus the bundled copies listed above.

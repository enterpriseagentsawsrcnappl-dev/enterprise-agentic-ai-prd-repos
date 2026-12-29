# agentic-core

**Shared core.** Configuration, database access, the error envelope, observability primitives and pagination shared by every chapter repo.


## Contents

| File | Purpose |
|---|---|
| `agentic/core/config.py` | Runtime configuration. |
| `agentic/core/db.py` | PostgreSQL access with a bounded connection pool. |
| `agentic/core/errors.py` | Stable error envelope: {code, message, trace_id, details}. |
| `agentic/core/observability/context.py` | Request-scoped correlation context (trace, tenant, actor). |
| `agentic/core/observability/logging.py` | Structured JSON logging with trace, tenant and actor correlation. |
| `agentic/core/observability/tracing.py` | OpenTelemetry setup. |
| `agentic/core/pagination.py` | Keyset (cursor) pagination helpers. Cursors are opaque to clients (api-conventions.md). |

## Shared package

`agentic-core` is the only shared package. This repo has no other chapter dependency.

## Third-party dependencies (pinned)

- `starlette==1.11.2`
- `fastapi==0.169.0`
- `opentelemetry-api==1.46.2`
- `opentelemetry-exporter-otlp-proto-http==1.46.2`
- `opentelemetry-sdk==1.46.2`
- `psycopg-pool==3.3.4`
- `psycopg[binary]==3.3.11`
- `pydantic-settings==2.16.4`
- `pydantic==2.14.4`

## Install

This repo installs on its own, with `agentic-core` alongside it. Run from the monorepo root folder:

```bash
pip install -e agentic-core
pip install -e agentic-core
```

## Tests

55 unit tests in `tests/unit/`.

```bash
cd agentic-core
pytest tests/unit
pytest tests/unit --cov=agentic --cov-report=term-missing   # line coverage
```

## Namespace

Python namespace `agentic.*` (PEP 420). This repo ships the modules under its own `agentic/` subpackage, plus the bundled copies listed above.

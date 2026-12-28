# ch12-llm-gateway

**Book chapter 12: Model Adapters, Structured Generation and Model Routing.** LLM gateway: routing by data classification, retries, fallback to an offline model, token budgets.

## Contents

| File | Purpose |
|---|---|
| `agentic/llm/gateway.py` | LLM Gateway and model router. |
| `agentic/llm/offline.py` | Offline chat model: a deterministic LangChain BaseChatModel for local development, CI and the demo. |

## Shared package

`agentic-core` is the only shared package. This repo has no other chapter dependency.

## Bundled from other chapters

These modules are copies of the owning repo's files, so this repo runs without it. Coverage omits them: they are tested in the owning repo. Update a copy when the owner changes.

| File | Owned by |
|---|---|
| `agentic/agent_sdk/contracts.py` | `ch11-agent-runtime-sdk` |

## Third-party dependencies (pinned)

- `langchain-core==1.9.7`
- `langchain-openai==1.8.11`

## Install

This repo installs on its own, with `agentic-core` alongside it. Run from the `prd-repos` folder:

```bash
pip install -e agentic-core
pip install -e ch12-llm-gateway
```

## Tests

29 unit tests in `tests/unit/`.

```bash
cd ch12-llm-gateway
pytest tests/unit
pytest tests/unit --cov=agentic --cov-report=term-missing   # line coverage
```

## Namespace

Python namespace `agentic.*` (PEP 420). This repo ships the modules under its own `agentic/` subpackage, plus the bundled copies listed above.

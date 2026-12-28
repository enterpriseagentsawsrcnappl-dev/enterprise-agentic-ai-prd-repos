# ch13-mcp-tool-registry

**Book chapter 13: Enterprise Tool Engineering and MCP Integration.** MCP tool registry, gateway and transports, the FastMCP servers and their manifest.

## Contents

| File | Purpose |
|---|---|
| `agentic/mcp/registry.py` | MCP and tool registry. |
| `agentic/mcp/servers/knowledge_server.py` | Knowledge MCP server (server name: knowledge-mcp). |
| `agentic/mcp/servers/ticket_server.py` | Ticketing MCP server (server name: ticketing-mcp). |
| `agentic/mcp/servers/web_research_server.py` | Web research MCP server (server name: web-research-mcp). |
| `agentic/mcp/tool_gateway.py` | Tool gateway: the only path from an agent to a tool. |
| `agentic/mcp/transports.py` | Tool transports. Only the in-process transport is enabled in this release. |

## Shared package

`agentic-core` is the only shared package. This repo has no other chapter dependency.

## Bundled from other chapters

These modules are copies of the owning repo's files, so this repo runs without it. Coverage omits them: they are tested in the owning repo. Update a copy when the owner changes.

| File | Owned by |
|---|---|
| `agentic/agent_sdk/contracts.py` | `ch11-agent-runtime-sdk` |
| `agentic/governance/audit.py` | `ch53-governance` |
| `agentic/policy/pdp.py` | `ch33-policy` |

## Third-party dependencies (pinned)

- `httpx==0.29.0`
- `jsonschema==4.26.0`
- `mcp==1.30.0`

## Install

This repo installs on its own, with `agentic-core` alongside it. Run from the `prd-repos` folder:

```bash
pip install -e agentic-core
pip install -e ch13-mcp-tool-registry
```

## Tests

102 unit tests in `tests/unit/`.

```bash
cd ch13-mcp-tool-registry
pytest tests/unit
pytest tests/unit --cov=agentic --cov-report=term-missing   # line coverage
```

## Namespace

Python namespace `agentic.*` (PEP 420). This repo ships the modules under its own `agentic/` subpackage, plus the bundled copies listed above.

## Host integration

`knowledge.search` needs a knowledge service. The host calls `agentic.mcp.servers.knowledge_server.bind_knowledge_service(service)` at start-up. Until then the tool refuses to run. The platform API (ch26) does this in `agentic/platform/container.py`.

# ch13-mcp-tool-registry

**Book chapter 13: Enterprise Tool Engineering and MCP Integration.** MCP tool registry, gateway and transports, the FastMCP servers and their manifest.

## Architecture and flow diagrams

### Architecture

```mermaid
flowchart LR
  Agent["Agent caller (outside this chapter)"] --> GW["ToolGateway in tool_gateway.py"]
  Manifest["mcp_servers/manifest.json"] --> Reg["ToolRegistry in registry.py"]
  Reg --> GW
  Reg --> States["tool_states table"]
  GW --> PDP["PolicyDecisionPoint in pdp.py"]
  PDP --> OPA["OPA service over HTTP"]
  GW --> TP["transport_for in transports.py"]
  TP --> IP["InProcessTransport local stand-in"]
  IP --> KS["knowledge_server knowledge-mcp"]
  IP --> TKS["ticket_server ticketing-mcp"]
  IP --> WRS["web_research_server web-research-mcp"]
  GW --> Inv["policy_decisions and tool_invocations tables"]
  GW --> Audit["AuditLog in audit.py"]
```

Source: [`docs/architecture.md`](docs/architecture.md)

### Request flow

```mermaid
sequenceDiagram
  participant Agent as "Agent caller (outside this chapter)"
  participant GW as "ToolGateway"
  participant Reg as "ToolRegistry"
  participant PDP as "PolicyDecisionPoint OPA"
  participant TP as "InProcessTransport"
  participant Tool as "Tool function in MCP server module"
  participant DB as "Postgres tables and AuditLog"
  Agent->>GW: invoke(ctx, tool_name, arguments, approved)
  GW->>Reg: get(tenant_id, tool_name)
  Reg-->>GW: effective tool entry
  GW->>GW: validate arguments with input_schema
  GW->>PDP: decide tool.invoke input
  PDP-->>GW: allow or deny with reasons
  GW->>DB: INSERT policy_decisions
  alt decision is allow
    GW->>TP: call(tool, arguments, context)
    TP->>Tool: run function under timeout_ms
    Tool-->>TP: result
    TP-->>GW: result
    GW->>GW: validate output size and output_schema
    GW->>DB: INSERT tool_invocations and audit record
    GW-->>Agent: ToolOutcome succeeded
  else reason is approval_required only
    GW->>DB: INSERT tool_invocations and audit record
    GW-->>Agent: ToolOutcome approval_required
  else deny
    GW-->>Agent: ToolOutcome denied
  end
```

Source: [`docs/request-flow.md`](docs/request-flow.md)

### Agentic flow

```mermaid
stateDiagram-v2
  [*] --> Lookup
  Lookup --> Rejected : unknown tool 404
  Lookup --> Denied : tool disabled
  Lookup --> ValidateArgs : tool enabled
  ValidateArgs --> Rejected : schema or size error 400 or 413
  ValidateArgs --> PolicyCheck : arguments valid
  PolicyCheck --> ApprovalRequired : only approval_required reason
  PolicyCheck --> Denied : deny
  PolicyCheck --> Execute : allow
  Execute --> Failed : timeout or exception or invalid output
  Execute --> Succeeded : output validated
  ApprovalRequired --> Recorded : tool_invocations and audit
  Denied --> Recorded : tool_invocations and audit
  Failed --> Recorded : tool_invocations and audit
  Succeeded --> Recorded : tool_invocations and audit
  Recorded --> [*]
  Rejected --> [*] : AppError raised
```

Source: [`docs/agentic-flow.md`](docs/agentic-flow.md)

### MCP and agent invocations

```mermaid
sequenceDiagram
  participant Agent as "Agent caller"
  participant GW as "ToolGateway"
  participant PDP as "PolicyDecisionPoint OPA"
  participant Srv as "In-process MCP server function"
  participant Human as "Human approver (agent hub in ch17)"
  Agent->>GW: discover(ctx, tool_names)
  GW->>PDP: decide tool.discover per enabled tool
  PDP-->>GW: allow for visible tools
  GW-->>Agent: name, version, risk, description
  Agent->>GW: invoke(ctx, tickets.create, arguments, approved false)
  GW->>PDP: decide tool.invoke with approved false
  PDP-->>GW: deny with approval_required
  GW-->>Agent: ToolOutcome approval_required
  Human->>Human: approve request
  Agent->>GW: invoke(ctx, tickets.create, arguments, approved true)
  GW->>PDP: decide tool.invoke with approved true
  PDP-->>GW: allow
  GW->>Srv: call function with context injected
  Srv-->>GW: output validated against output_schema
  GW-->>Agent: ToolOutcome succeeded
```

Source: [`docs/mcp-agent-invocations.md`](docs/mcp-agent-invocations.md)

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

This repo installs on its own, with `agentic-core` alongside it. Run from the monorepo root folder:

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

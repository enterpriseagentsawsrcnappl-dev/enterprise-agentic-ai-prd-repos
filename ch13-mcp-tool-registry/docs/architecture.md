# Architecture of the MCP tool registry, gateway and servers

This diagram shows how ToolRegistry loads the manifest, how ToolGateway is the only path from a caller to a tool, and how the in-process transport reaches the FastMCP server modules. Policy decisions come from an OPA service over HTTP, and each decision and invocation is recorded in Postgres tables and the audit log. Only the in-process transport is enabled in this release, and the local stand-ins are the in-process tool modules that run without a separate MCP server process.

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

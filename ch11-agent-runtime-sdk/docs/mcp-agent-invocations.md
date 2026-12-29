# MCP agent invocations in the agent SDK (none in this chapter, closest path shown)

This chapter has no MCP client, tool registry or tool call, so no MCP invocation is shown. The closest path is the host loop checking cancellation and budget, then recording a tool call in RunContext.tools_called, where each entry carries the tool name, its risk level and its status. Side-effecting risk levels are declared in SIDE_EFFECT_RISKS, but the contracts here do not enforce any approval.

```mermaid
sequenceDiagram
  participant Host as "Host agent loop (outside this chapter)"
  participant RC as "RunContext"
  participant TS as "ToolSpec"
  Host->>RC: check_cancel()
  Host->>RC: check_budget(extra_tokens)
  Host->>TS: read name, risk and required_permissions
  Note over Host,TS: risk in SIDE_EFFECT_RISKS marks a side effect
  Host->>RC: tools_called append (tool, risk, status)
```

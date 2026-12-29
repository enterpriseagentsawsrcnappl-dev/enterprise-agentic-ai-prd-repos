# Tool invocation identity path (no MCP or agent invocation in this chapter)

This chapter has no MCP tool and no agent, so it contains no MCP invocation. The closest call path is the platform's direct tool route, where the verified principal's permissions and clearance are carried into the `RunContext` that the tool gateway uses for its policy input. The policy decision itself happens in ch33.

```mermaid
sequenceDiagram
  participant C as "Client"
  participant Deps as "deps require tools invoke"
  participant Auth as "auth.py verify_token"
  participant Route as "tools route invoke_tool"
  participant GW as "ToolGateway invoke"
  C->>Deps: POST v1 tools name invoke with Bearer token
  Deps->>Auth: verify_token
  Auth-->>Deps: Principal with roles and permissions
  Deps->>Deps: check tools invoke permission
  Deps-->>Route: principal
  Route->>Route: RunContext with permissions and allowed_classifications
  Route->>GW: invoke ctx tool arguments
  GW-->>Route: ToolOutcome after policy decision ch33
  Route-->>C: outcome as dict
```

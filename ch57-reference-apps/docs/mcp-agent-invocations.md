# Catalogue references to agent tools without MCP
This chapter has no MCP client, tool registry or agent loop, so the diagram shows the closest call path: the catalogue names the tools and template in each record as strings, and a consumer resolves them elsewhere. The catalogue itself performs no policy or approval check; those checks live in the ToolGateway of chapter 42 that the architecture text refers to.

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

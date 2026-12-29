# Platform API architecture

This diagram shows the FastAPI control plane and the services its composition root builds once per process. Routes pass through the dependencies in `deps.py`, runs execute in `AgentRuntime` with LangGraph checkpoints, and every tool call goes through `ToolGateway` to the policy engine, the in-process MCP transport and the knowledge service. Postgres and Redis are local stand-ins for the managed services used in the Azure deployment in ch29, and OPA runs as a Compose service locally and as a sidecar in Azure.

```mermaid
flowchart TD
  Client["Client or Agent Studio UI ch30"] --> Main["FastAPI create_app in main.py"]
  Main --> Deps["deps.py current_principal require enforce_rate_limit"]
  Main --> Routes["routes agents knowledge tools governance memory"]
  Deps --> Container["container.py build_container"]
  Routes --> Container
  Container --> Runtime["AgentRuntime in runtime.py"]
  Runtime --> Templates["TEMPLATES research knowledge workflow"]
  Runtime --> Strands["strands_adapter run_knowledge_with_strands"]
  Runtime --> Events["EventStore agent_sdk events.py"]
  Templates --> Common["agents common retrieve answer verify"]
  Common --> GW["ToolGateway in mcp tool_gateway.py"]
  Common --> LLM["LLMGateway in llm gateway.py"]
  Common --> Mem["MemoryService in memory service.py"]
  Common --> Approvals["ApprovalService in hub approvals.py"]
  GW --> Registry["ToolRegistry from mcp_servers manifest.json"]
  GW --> PDP["OpaPolicyDecisionPoint in policy pdp.py"]
  GW --> Transport["InProcessTransport in mcp transports.py"]
  GW --> Audit["AuditLog in governance audit.py"]
  Transport --> KServer["knowledge_server knowledge.search"]
  KServer --> Knowledge["KnowledgeService in knowledge service.py"]
  PDP --> OPA["OPA server with policy bundle from ch33"]
  LLM --> Offline["offline model local stand-in"]
  LLM --> AzureChat["Azure OpenAI chat optional provider"]
  Knowledge --> PG[("PostgreSQL with pgvector local stand-in")]
  Runtime --> PG
  Container --> Redis[("Redis rate limit local stand-in")]
```

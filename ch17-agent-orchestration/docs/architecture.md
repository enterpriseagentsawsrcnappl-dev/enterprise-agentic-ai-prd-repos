# Architecture of the agent hub runtime and templates

This diagram shows AgentRuntime running each run on a worker pool, dispatching it either to a LangGraph template from the template registry or to the Strands adapter. Both paths share AgentDeps, which gives agents the ToolGateway, LLMGateway, memory and approval services. Run state, checkpoints and knowledge live in PostgreSQL, and the offline model and hash embedder are local stand-ins for cloud providers.

```mermaid
flowchart LR
  Host["Host API caller (outside this chapter)"] --> RT["AgentRuntime in runtime.py"]
  RT --> Reg["TEMPLATES in agents registry"]
  Reg --> RA["research_agent build_graph"]
  Reg --> KA["knowledge_assistant build_graph"]
  RT --> SA["run_knowledge_with_strands in strands_adapter.py"]
  SA --> SM["OfflineStrandsModel local stand-in or OpenAIModel"]
  RA --> Deps["AgentDeps in common.py"]
  KA --> Deps
  SA --> Deps
  Deps --> TG["ToolGateway in tool_gateway.py"]
  Deps --> LLM["LLMGateway in gateway.py"]
  Deps --> Mem["MemoryService in memory service.py"]
  Deps --> Appr["ApprovalService in hub approvals.py"]
  TG --> Reg2["ToolRegistry and PolicyDecisionPoint"]
  TG --> Knw["KnowledgeService search"]
  LLM --> Off["OfflineChatModel local stand-in"]
  LLM --> Az["Azure OpenAI chat deployment"]
  RT --> PG[("PostgreSQL agent_runs, checkpoints, run_events")]
  Mem --> PG
  Appr --> PG
  Knw --> PG
```

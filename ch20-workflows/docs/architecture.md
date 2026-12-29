# Architecture of the approval-gated workflow agent

This diagram shows the workflow template, a LangGraph StateGraph that the host registers with register_template. Its approval gate uses ApprovalService to store a pending row and interrupt the graph, and side-effecting tools run only through ToolGateway after a human approval. Tool modules, the checkpointer and the approval decision API are supplied by the host, since this chapter ships only the template and its shared building blocks.

```mermaid
flowchart LR
  Host["Host application (outside this chapter)"] --> Reg["register_template in agents registry"]
  Host --> Api["approval decision API (outside this chapter)"]
  Reg --> WA["workflow_agent build_graph"]
  WA --> Deps["AgentDeps in common.py"]
  Deps --> TG["ToolGateway in tool_gateway.py"]
  Deps --> AP["ApprovalService in hub approvals.py"]
  Deps --> LLM["LLMGateway in gateway.py"]
  Deps --> Mem["MemoryService in memory service.py"]
  TG --> Reg2["ToolRegistry and PolicyDecisionPoint"]
  TG --> TP["transport_for in transports.py"]
  TP --> Tools["ticket tool functions host-provided"]
  TG --> Audit["AuditLog in audit.py"]
  AP --> PG[("PostgreSQL approvals table")]
  Api --> AP
  Host --> CP["PostgresSaver checkpointer (host-provided)"]
  CP --> WA
  LLM --> Off["OfflineChatModel local stand-in"]
```

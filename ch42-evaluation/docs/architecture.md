# Evaluation harness architecture
The harness loads versioned golden datasets and runs each case through the same LangGraph templates the runtime uses, with side effects stubbed. Agent tool calls still pass through the ToolGateway, which checks the registry, JSON Schema, OPA policy and audit before any tool runs. The in-memory checkpointer and pending-approval stub are local stand-ins for the production Postgres checkpointer and approval service.

```mermaid
flowchart TD
  Datasets[("evals/datasets JSON suites")] --> Harness["run_suite and load_suites in agentic/evaluation/harness.py"]
  Harness --> Templates["TEMPLATES registry in agentic/agents/registry.py"]
  Templates --> Graphs["LangGraph templates research, knowledge and workflow"]
  Graphs --> Common["agents/common.py retrieve recall verify_grounding"]
  Graphs --> LLM["LLMGateway in agentic/llm/gateway.py"]
  LLM --> Offline["OfflineChatModel local stand-in"]
  LLM --> AzureChat["AzureChatOpenAI when configured"]
  Common --> Gateway["ToolGateway in agentic/mcp/tool_gateway.py"]
  Gateway --> Registry["ToolRegistry from mcp_servers manifest"]
  Gateway --> PDP["OpaPolicyDecisionPoint over HTTP"]
  Gateway --> Transport["InProcessTransport in agentic/mcp/transports.py"]
  Gateway --> Audit["AuditLog in agentic/governance/audit.py"]
  Graphs --> Checkpoint["MemorySaver local stand-in for Postgres checkpoints"]
  Harness --> Pending["_PendingApprovals local stand-in for ApprovalService"]
  Graphs --> Memory["MemoryService from agentic/memory/service.py"]
```

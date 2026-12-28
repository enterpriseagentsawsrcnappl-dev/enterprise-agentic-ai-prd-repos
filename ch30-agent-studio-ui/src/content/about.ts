export interface PrdMapping {
  id: string;
  title: string;
  module: string;
  status: 'Implemented' | 'In progress' | 'Designed';
}

/** Maps each PRD in docs/prds to the module that implements it in this repository. */
export const PRD_MAP: PrdMapping[] = [
  { id: 'PRD-001', title: 'Platform foundation', module: 'ch26-platform-api: agentic/platform/api/', status: 'Implemented' },
  { id: 'PRD-002', title: 'Agent runtime and SDK', module: 'ch11-agent-runtime-sdk: agentic/agent_sdk/contracts.py', status: 'Implemented' },
  { id: 'PRD-003', title: 'Agent hub and orchestrator', module: 'ch17-agent-orchestration: agentic/agents/, agentic/hub/', status: 'Implemented' },
  { id: 'PRD-004', title: 'LLM gateway and model router', module: 'ch12-llm-gateway: agentic/llm/ (gateway.py, offline.py; Azure OpenAI when configured)', status: 'Implemented' },
  { id: 'PRD-005', title: 'MCP and tool registry', module: 'ch13-mcp-tool-registry: agentic/mcp/tool_gateway.py', status: 'Implemented' },
  { id: 'PRD-006', title: 'Knowledge and RAG platform', module: 'ch24-knowledge-rag: agentic/knowledge/ (ingestion/, service.py hybrid RRF search)', status: 'Implemented' },
  { id: 'PRD-007', title: 'Embedding and vector service', module: 'ch38-embeddings-vector: agentic/embeddings/embeddings.py; pgvector in ch24-knowledge-rag: agentic/knowledge/service.py', status: 'Implemented' },
  { id: 'PRD-008', title: 'Agent memory', module: 'ch37-agent-memory: agentic/memory/', status: 'Implemented' },
  { id: 'PRD-009', title: 'Identity and zero trust', module: 'ch32-identity: agentic/identity/ (auth.py, rbac.py)', status: 'Implemented' },
  { id: 'PRD-010', title: 'Authorization and policy enforcement', module: 'ch33-policy: agentic/policy/pdp.py, policies/platform/authz.rego', status: 'Implemented' },
  { id: 'PRD-011', title: 'Agent Studio React portal', module: 'ch30-agent-studio-ui: src/', status: 'Implemented' },
  { id: 'PRD-012', title: 'Evaluation and quality engineering', module: 'ch42-evaluation: agentic/evaluation/harness.py', status: 'Implemented' },
  { id: 'PRD-013', title: 'Observability and AgentOps', module: 'ch43-observability: agentic/observability/metrics.py; OpenTelemetry tracing in agentic-core', status: 'Implemented' },
  { id: 'PRD-014', title: 'Enterprise integration and data connectors', module: 'ch21-connectors: agentic/connectors/http_json.py (HTTP JSON only)', status: 'In progress' },
  { id: 'PRD-015', title: 'Workflow and event processing', module: 'ch20-workflows: agentic/workflows/workflow_agent.py', status: 'In progress' },
  { id: 'PRD-016', title: 'Multi-tenant governance', module: 'ch53-governance: agentic/governance/; ch26-platform-api: agentic/platform/api/routes/governance.py', status: 'Implemented' },
  { id: 'PRD-017', title: 'Scalability, resilience and FinOps', module: 'ch29-infrastructure: azure/main.bicep (compiles; not yet deployed); ch32-identity: agentic/identity/ratelimit.py (Redis rate limits)', status: 'Designed' },
  { id: 'PRD-018', title: 'Reference applications and capstone', module: 'ch57-reference-apps: agentic/reference/catalog.py; ch26-platform-api: agentic/platform/api/routes/platform.py (/v1/reference-apps)', status: 'Implemented' },
];

export interface ReferenceAppSummary {
  name: string;
  template: 'research' | 'workflow' | 'knowledge';
  purpose: string;
  flow: string[];
}

export const REFERENCE_APPS: ReferenceAppSummary[] = [
  {
    name: 'Research assistant',
    template: 'research',
    purpose: 'Answers open questions by planning sub-questions, searching the knowledge base and citing sources.',
    flow: ['plan', 'retrieve', 'synthesise', 'cite'],
  },
  {
    name: 'Enterprise workflow agent',
    template: 'workflow',
    purpose: 'Runs a multi-step business process (for example a refund or access request) and pauses for approval on risky steps.',
    flow: ['intake', 'validate', 'approval gate', 'execute', 'notify'],
  },
  {
    name: 'Enterprise knowledge assistant',
    template: 'knowledge',
    purpose: 'Grounded Q and A over company documents with permission-aware retrieval and citations.',
    flow: ['classify question', 'hybrid retrieve', 'ground answer', 'cite'],
  },
];

export interface DeliveryPhase {
  phase: string;
  title: string;
  scope: string[];
}

export const DELIVERY_PHASES: DeliveryPhase[] = [
  {
    phase: 'Phase 0',
    title: 'Foundation',
    scope: ['Repository layout, Docker Compose, PostgreSQL 16 with pgvector, Redis, health endpoints', 'Auth, RBAC and tenant scoping (PRD-001, 009, 016)'],
  },
  {
    phase: 'Phase 1',
    title: 'Agents and tools',
    scope: ['Agent SDK contract, LangGraph and Strands adapters (PRD-002, 003)', 'MCP tool registry and tool gateway with OPA checks (PRD-005, 010)'],
  },
  {
    phase: 'Phase 2',
    title: 'Knowledge and memory',
    scope: ['Ingestion pipeline and hybrid retrieval with RRF (PRD-006, 007)', 'Memory types and tenant memory controls (PRD-008)'],
  },
  {
    phase: 'Phase 3',
    title: 'Experience and operations',
    scope: ['Agent Studio UI, approvals and run timelines (PRD-011)', 'Evaluations, observability, connectors and workflows (PRD-012, 013, 014, 015)'],
  },
  {
    phase: 'Phase 4',
    title: 'Release',
    scope: ['Reference applications and capstone (PRD-018)', 'Azure Container Apps deployment, scaling and FinOps guardrails (PRD-017)'],
  },
];

export interface ArchitectureLayer {
  name: string;
  detail: string;
}

export const ARCHITECTURE_LAYERS: ArchitectureLayer[] = [
  { name: 'React UI', detail: 'Agent Studio: same-origin SPA; holds only the bearer token.' },
  { name: 'FastAPI API', detail: 'Auth (JWT), RBAC, rate limits, error envelopes with trace_id, OpenAPI 3.1.' },
  { name: 'Agent hub and runtime', detail: 'LangGraph and Strands adapters behind one SDK contract; run events and idempotency.' },
  { name: 'LLM gateway', detail: 'Azure OpenAI for chat and embeddings, or an offline provider for local work.' },
  { name: 'MCP tool registry', detail: 'In-process MCP servers. Every call passes schema check, OPA, approval gate, execution and audit.' },
  { name: 'OPA policy', detail: 'Rego decisions for tools, memory and data access.' },
  { name: 'PostgreSQL and pgvector', detail: 'Relational state, checkpoints, audit and vector embeddings.' },
  { name: 'Redis and OpenTelemetry', detail: 'Rate-limit counters, caching, traces and metrics for every hop.' },
];

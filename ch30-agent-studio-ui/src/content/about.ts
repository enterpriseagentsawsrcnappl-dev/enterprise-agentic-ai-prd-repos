export interface CapabilityMapping {
  id: string;
  title: string;
  module: string;
  status: 'Implemented' | 'In progress' | 'Designed';
}

/** Maps each capability area to the module that implements it in this repository. */
export const CAPABILITY_MAP: CapabilityMapping[] = [
  { id: 'CAP-001', title: 'Platform foundation', module: 'ch26-platform-api: agentic/platform/api/', status: 'Implemented' },
  { id: 'CAP-002', title: 'Agent runtime and SDK', module: 'ch11-agent-runtime-sdk: agentic/agent_sdk/contracts.py', status: 'Implemented' },
  { id: 'CAP-003', title: 'Agent hub and orchestrator', module: 'ch17-agent-orchestration: agentic/agents/, agentic/hub/', status: 'Implemented' },
  { id: 'CAP-004', title: 'LLM gateway and model router', module: 'ch12-llm-gateway: agentic/llm/ (gateway.py, offline.py; Azure OpenAI when configured)', status: 'Implemented' },
  { id: 'CAP-005', title: 'MCP and tool registry', module: 'ch13-mcp-tool-registry: agentic/mcp/tool_gateway.py', status: 'Implemented' },
  { id: 'CAP-006', title: 'Knowledge and RAG platform', module: 'ch24-knowledge-rag: agentic/knowledge/ (ingestion/, service.py hybrid RRF search)', status: 'Implemented' },
  { id: 'CAP-007', title: 'Embedding and vector service', module: 'ch38-embeddings-vector: agentic/embeddings/embeddings.py; pgvector in ch24-knowledge-rag: agentic/knowledge/service.py', status: 'Implemented' },
  { id: 'CAP-008', title: 'Agent memory', module: 'ch37-agent-memory: agentic/memory/', status: 'Implemented' },
  { id: 'CAP-009', title: 'Identity and zero trust', module: 'ch32-identity: agentic/identity/ (auth.py, rbac.py)', status: 'Implemented' },
  { id: 'CAP-010', title: 'Authorization and policy enforcement', module: 'ch33-policy: agentic/policy/pdp.py, policies/platform/authz.rego', status: 'Implemented' },
  { id: 'CAP-011', title: 'Agent Studio React portal', module: 'ch30-agent-studio-ui: src/', status: 'Implemented' },
  { id: 'CAP-012', title: 'Evaluation and quality engineering', module: 'ch42-evaluation: agentic/evaluation/harness.py', status: 'Implemented' },
  { id: 'CAP-013', title: 'Observability and AgentOps', module: 'ch43-observability: agentic/observability/metrics.py; OpenTelemetry tracing in agentic-core', status: 'Implemented' },
  { id: 'CAP-014', title: 'Enterprise integration and data connectors', module: 'ch21-connectors: agentic/connectors/http_json.py (HTTP JSON only)', status: 'In progress' },
  { id: 'CAP-015', title: 'Workflow and event processing', module: 'ch20-workflows: agentic/workflows/workflow_agent.py', status: 'In progress' },
  { id: 'CAP-016', title: 'Multi-tenant governance', module: 'ch53-governance: agentic/governance/; ch26-platform-api: agentic/platform/api/routes/governance.py', status: 'Implemented' },
  { id: 'CAP-017', title: 'Scalability, resilience and FinOps', module: 'ch29-infrastructure: azure/main.bicep (compiles; not yet deployed); ch32-identity: agentic/identity/ratelimit.py (Redis rate limits)', status: 'Designed' },
  { id: 'CAP-018', title: 'Reference applications and capstone', module: 'ch57-reference-apps: agentic/reference/catalog.py; ch26-platform-api: agentic/platform/api/routes/platform.py (/v1/reference-apps)', status: 'Implemented' },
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
    scope: ['Repository layout, Docker Compose, PostgreSQL 16 with pgvector, Redis, health endpoints', 'Auth, RBAC and tenant scoping'],
  },
  {
    phase: 'Phase 1',
    title: 'Agents and tools',
    scope: ['Agent SDK contract, LangGraph and Strands adapters', 'MCP tool registry and tool gateway with OPA checks'],
  },
  {
    phase: 'Phase 2',
    title: 'Knowledge and memory',
    scope: ['Ingestion pipeline and hybrid retrieval with RRF', 'Memory types and tenant memory controls'],
  },
  {
    phase: 'Phase 3',
    title: 'Experience and operations',
    scope: ['Agent Studio UI, approvals and run timelines', 'Evaluations, observability, connectors and workflows'],
  },
  {
    phase: 'Phase 4',
    title: 'Release',
    scope: ['Reference applications and capstone', 'Azure Container Apps deployment, scaling and FinOps guardrails'],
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

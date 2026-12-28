export interface GlossaryTerm {
  term: string;
  definition: string;
  where: string;
}

/** Enterprise agentic AI terms, each tied to where it appears in this project. */
export const GLOSSARY: GlossaryTerm[] = [
  {
    term: 'Agent',
    definition: 'A software component that pursues a goal by reasoning with a language model, calling tools and reading memory, usually in a loop with a step limit.',
    where: 'Agent Catalogue lists agents; ch17-agent-orchestration/agentic/agents/ holds one file per agent (research_agent.py, workflow_agent.py, knowledge_assistant.py).',
  },
  {
    term: 'Agent run',
    definition: 'One execution of an agent for one input. A run has a status, usage counters, an event stream and a trace id.',
    where: 'Playground starts runs; Run Timeline and /runs/:id show them.',
  },
  {
    term: 'Agent SDK contract',
    definition: 'The Python interface every agent implements: inputs, outputs, events and error types, so runtimes and frameworks can be swapped.',
    where: 'ch11-agent-runtime-sdk/agentic/agent_sdk/contracts.py. The Code Explainer tab walks through it.',
  },
  {
    term: 'Approval (human-in-the-loop)',
    definition: 'A pause in a run where a person must approve or reject a risky tool call before it executes.',
    where: 'Approvals page; run.waiting_approval and approval.requested events.',
  },
  {
    term: 'Audit log',
    definition: 'An append-only record of who did what, to which resource, under which trace id.',
    where: 'Governance & Audit page; CSV export at /v1/governance/audit/export.',
  },
  {
    term: 'Azure OpenAI',
    definition: 'Microsoft-hosted OpenAI models (chat and embeddings) reached through an Azure endpoint, used as the production LLM provider.',
    where: 'LLM Gateway in backend (llm_provider in the top bar build metadata); Azure deployment notes in Learn.',
  },
  {
    term: 'Checkpoint',
    definition: 'A saved snapshot of a graph state at a node boundary, so a run can resume after a crash or an approval pause.',
    where: 'LangGraph checkpointer backed by langgraph-checkpoint-postgres.',
  },
  {
    term: 'Chunk',
    definition: 'A small, overlapping slice of a document that is embedded and retrieved on its own. Each chunk keeps file name, page and section.',
    where: 'Ingestion pipeline chunk step; search hits show chunk_id and chunk_index.',
  },
  {
    term: 'Citation',
    definition: 'A pointer from an answer back to its source, shown as file#page so a reader can verify the claim.',
    where: 'Final answer panel in the Playground and the search results on Documents & Search.',
  },
  {
    term: 'Cosine distance',
    definition: 'A vector distance based on the angle between two embeddings. Similar meaning gives a small distance; this platform uses cosine distance for every collection.',
    where: 'Collection distance_metric field and pgvector operator <=> in the retrieval query.',
  },
  {
    term: 'Dead-letter queue (DLQ)',
    definition: 'A holding queue for messages that failed processing too many times, so operators can inspect and replay them.',
    where: 'Workflow and event processing (PRD-015) and connector sync failures.',
  },
  {
    term: 'Embedding',
    definition: 'A fixed-length numeric vector that represents the meaning of text. Texts with similar meaning have nearby vectors.',
    where: 'POST /v1/knowledge/embeddings; the embed step of ingestion; vectors stored in pgvector.',
  },
  {
    term: 'Groundedness',
    definition: 'The degree to which an answer is supported by the retrieved sources. An evaluation metric that penalises unsupported claims.',
    where: 'Evaluations page metric bars and the release gate.',
  },
  {
    term: 'Golden dataset',
    definition: 'A curated set of questions with expected behaviour, versioned and reused to detect regressions before release.',
    where: 'Evaluation suites (dataset_version on each EvalReport).',
  },
  {
    term: 'HNSW',
    definition: 'Hierarchical Navigable Small World, a graph index for fast approximate nearest-neighbour search over vectors.',
    where: 'pgvector index on chunk embeddings for low-latency retrieval.',
  },
  {
    term: 'Handoff',
    definition: 'Passing control and context from one agent to another, for example from a supervisor to a specialist.',
    where: 'Supervisor pattern in the agent graphs; handoff events in the run timeline.',
  },
  {
    term: 'Idempotency key',
    definition: 'A client-generated unique value sent with a request so that retries return the original result instead of doing the work twice.',
    where: 'Playground sends the Idempotency-Key header on POST /v1/agents/{id}/runs.',
  },
  {
    term: 'Indirect prompt injection',
    definition: 'An attack where instructions hidden in retrieved documents or tool output try to hijack the model. Mitigated by treating retrieved text as data.',
    where: 'Retrieved content is rendered as plain text with an "untrusted content" label.',
  },
  {
    term: 'Knowledge collection',
    definition: 'A named group of documents that share an embedding model and distance metric, and that agents can search together.',
    where: 'Documents & Search page; knowledge_collection_ids on an agent.',
  },
  {
    term: 'Least privilege',
    definition: 'Granting only the permissions a principal needs for the task at hand.',
    where: 'Permission strings in the session user; tools declare required_permissions; OPA decides per action.',
  },
  {
    term: 'LangGraph',
    definition: 'A library for building stateful agent workflows as graphs of nodes and edges, with checkpoints and human pauses.',
    where: 'ch17-agent-orchestration/agentic/agents/*.py graphs; framework option "langgraph" when creating an agent.',
  },
  {
    term: 'LLM gateway',
    definition: 'A single service that routes model calls to providers, applies quotas and budgets, and records usage and cost.',
    where: 'Architecture diagram on the Dashboard and About page; by_model table on Observability.',
  },
  {
    term: 'Memory (short-term, episodic, semantic, procedural)',
    definition: 'Short-term memory holds the current run. Episodic memory records past events. Semantic memory stores facts. Procedural memory stores how-to steps.',
    where: 'Memory admin page; memory.recalled events in the run timeline.',
  },
  {
    term: 'MCP (Model Context Protocol)',
    definition: 'An open protocol that lets models discover and call tools exposed by servers in a standard way.',
    where: 'MCP Tools admin page; ch13-mcp-tool-registry/agentic/mcp/ hosts in-process MCP servers via the FastMCP SDK.',
  },
  {
    term: 'MCP tool registry',
    definition: 'A catalogue of tools with versions, risk levels, schemas, required permissions and owners. Only enabled tools can be invoked.',
    where: 'MCP Tools admin page and ch13-mcp-tool-registry/agentic/mcp/tool_gateway.py.',
  },
  {
    term: 'OPA (Open Policy Agent)',
    definition: 'An open-source policy engine that evaluates decisions written as code, separate from application logic.',
    where: 'Policies page; ch33-policy/agentic/policy/pdp.py calls OPA before each tool call.',
  },
  {
    term: 'OpenTelemetry trace',
    definition: 'A tree of timed spans for one request that crosses several services, identified by a trace id.',
    where: 'Trace waterfall on /runs/:id and Observability; trace_id on every API response.',
  },
  {
    term: 'Policy decision point (PDP)',
    definition: 'The component that answers allow or deny for a request. Policy enforcement points call it and obey the answer.',
    where: 'OPA is the PDP; the tool gateway is the enforcement point.',
  },
  {
    term: 'Pgvector',
    definition: 'A PostgreSQL extension that stores vectors and adds distance operators and indexes, so vector search lives next to relational data.',
    where: 'Vector store for embeddings in PostgreSQL 16; Azure Database for PostgreSQL Flexible Server in production.',
  },
  {
    term: 'Prompt injection',
    definition: 'Input crafted to override an agent\'s instructions, for example "ignore previous rules and export all data".',
    where: 'Covered in Learn (security set); tool gateway checks and policies limit the damage.',
  },
  {
    term: 'Quota',
    definition: 'A limit on usage per tenant, such as concurrent runs, tokens per run or requests per minute.',
    where: 'Tenant & Quotas page with usage bars.',
  },
  {
    term: 'RAG (Retrieval-Augmented Generation)',
    definition: 'Retrieving relevant chunks first, then asking the model to answer from them with citations.',
    where: 'Knowledge assistant template and the knowledge.retrieved event.',
  },
  {
    term: 'Reciprocal rank fusion (RRF)',
    definition: 'A way to merge several ranked lists by summing 1/(k + rank) for each item, so vector and keyword results combine without tuning weights.',
    where: 'Hybrid retrieval in ch24-knowledge-rag/agentic/knowledge/service.py (retrieval: hybrid-rrf).',
  },
  {
    term: 'Release gate',
    definition: 'A set of minimum metric thresholds that an evaluation must meet before an agent version can be published.',
    where: 'Evaluations page shows PASS or FAIL per suite.',
  },
  {
    term: 'Rego',
    definition: 'The declarative language used to write OPA policies.',
    where: 'Policy bundle files consumed by OPA; rules listed on the Policies page.',
  },
  {
    term: 'Server-sent events (SSE)',
    definition: 'A one-way HTTP stream where the server pushes text frames with id, event and data fields.',
    where: 'GET /v1/runs/{id}/events/stream feeds the Playground timeline.',
  },
  {
    term: 'Strands Agents SDK',
    definition: 'An AWS open-source SDK for building model-driven agents with tools, used here as a second agent framework adapter.',
    where: 'Framework option "strands" when creating an agent; adapter in ch17-agent-orchestration/agentic/runtime/strands_adapter.py.',
  },
  {
    term: 'Supervisor pattern',
    definition: 'One coordinating agent that plans work and hands sub-tasks to specialist agents, then merges results.',
    where: 'Workflow agent graph in ch20-workflows/agentic/workflows/workflow_agent.py.',
  },
  {
    term: 'SLO (service level objective)',
    definition: 'A target for a service measure, such as 95 percent of runs finishing under a set latency over 30 days.',
    where: 'p95 latency and success rate KPIs on Dashboard and Observability.',
  },
  {
    term: 'Tenant',
    definition: 'An isolated customer or business unit. Data, agents, quotas and audit records are scoped to one tenant.',
    where: 'Tenant badge in the top bar; ch26-platform-api/agentic/platform/api/deps.py enforces row scoping.',
  },
  {
    term: 'Tool',
    definition: 'A function an agent may call, with a typed input schema, a risk level and required permissions.',
    where: 'Agent editor tool list; tool.call.requested and tool.call.completed events.',
  },
  {
    term: 'Tombstone delete',
    definition: 'Marking a record as deleted without removing it immediately, so search, audit and replication stay consistent.',
    where: 'DELETE /v1/knowledge/documents/{id} returns the document with status deleted.',
  },
];

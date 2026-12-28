export type ToolCategory =
  | 'Language and runtime'
  | 'Backend API'
  | 'Agents and orchestration'
  | 'Tools and protocols'
  | 'Data and retrieval'
  | 'Security and policy'
  | 'Observability'
  | 'LLM and embeddings'
  | 'Cloud (Azure)'
  | 'Delivery and testing'
  | 'Frontend';

export interface ToolEntry {
  name: string;
  category: ToolCategory;
  version: string;
  role: string;
  why: string;
}

export const TOOL_CATEGORIES: ToolCategory[] = [
  'Language and runtime',
  'Backend API',
  'Agents and orchestration',
  'Tools and protocols',
  'Data and retrieval',
  'Security and policy',
  'Observability',
  'LLM and embeddings',
  'Cloud (Azure)',
  'Delivery and testing',
  'Frontend',
];

export const TOOLS: ToolEntry[] = [
  { name: 'Python', category: 'Language and runtime', version: '3.12', role: 'Backend language for the API, agents, ingestion and tests.', why: 'Mature AI and data ecosystem; typing and async support for I/O-heavy agent code.' },
  { name: 'FastAPI', category: 'Backend API', version: '0.115+', role: 'HTTP API with dependency injection, streaming responses and generated OpenAPI.', why: 'Async-first, typed request models and automatic Swagger UI at /docs.' },
  { name: 'Pydantic v2', category: 'Backend API', version: '2.x', role: 'Request, response and configuration models with validation.', why: 'Fast validation in Rust core; the same models produce the OpenAPI schema.' },
  { name: 'Uvicorn', category: 'Backend API', version: '0.30+', role: 'ASGI server that runs the FastAPI app in the container.', why: 'Standard production server for ASGI with HTTP/1.1 streaming support.' },
  { name: 'LangChain (langchain-core, langchain-openai)', category: 'Agents and orchestration', version: '0.3.x', role: 'Model, prompt and embedding interfaces; Azure OpenAI chat and embedding clients.', why: 'Common abstractions so models and embeddings can be swapped without changing agent code.' },
  { name: 'LangGraph', category: 'Agents and orchestration', version: '0.2.x', role: 'Stateful agent graphs with conditional edges, loops and human interrupts.', why: 'Explicit control flow is easier to audit than free-form loops.' },
  { name: 'langgraph-checkpoint-postgres', category: 'Agents and orchestration', version: '2.x', role: 'Persists graph checkpoints in PostgreSQL.', why: 'Runs survive restarts and can pause for approvals using the same database.' },
  { name: 'Strands Agents SDK', category: 'Agents and orchestration', version: '1.x', role: 'Model-driven agent framework used as the second adapter behind the SDK contract.', why: 'Shows that the contract, not a framework, is the stable interface.' },
  { name: 'Model Context Protocol (MCP) Python SDK (FastMCP)', category: 'Tools and protocols', version: '1.x', role: 'Defines and hosts in-process MCP servers that expose tools with typed schemas.', why: 'An open standard for tool discovery and calls, so tools stay portable.' },
  { name: 'PostgreSQL 16', category: 'Data and retrieval', version: '16', role: 'System of record for agents, runs, events, approvals, audit and documents.', why: 'Transactions, JSONB and row-level tenant scoping in one engine.' },
  { name: 'pgvector', category: 'Data and retrieval', version: '0.7+', role: 'Vector column type, cosine distance operator and HNSW index for embeddings.', why: 'Keeps vectors next to relational data, so one backup and one access model covers both.' },
  { name: 'psycopg 3 and psycopg-pool', category: 'Data and retrieval', version: '3.2+', role: 'PostgreSQL driver and connection pool used by repositories.', why: 'Native async support and pooling that caps connections under load.' },
  { name: 'Redis 7', category: 'Data and retrieval', version: '7', role: 'Rate-limit counters and short-lived caches.', why: 'Atomic counters with expiry suit per-tenant request limits.' },
  { name: 'Open Policy Agent (OPA)', category: 'Security and policy', version: '0.70+', role: 'Policy decision point. Called before every tool invocation and memory access.', why: 'Policies live outside application code and can be tested and versioned.' },
  { name: 'Rego', category: 'Security and policy', version: 'OPA v1', role: 'Language for the policy rules evaluated by OPA.', why: 'Declarative rules that are easy to review in a pull request.' },
  { name: 'PyJWT', category: 'Security and policy', version: '2.9+', role: 'Creates and verifies bearer tokens with issuer, audience and expiry checks.', why: 'Small, widely reviewed library for standard JWT handling.' },
  { name: 'OpenTelemetry API and SDK', category: 'Observability', version: '1.27+', role: 'Spans and metrics for every run, model call, policy check and tool call.', why: 'Vendor-neutral tracing; the trace waterfall in this UI is built from these spans.' },
  { name: 'pypdf', category: 'Data and retrieval', version: '4.x', role: 'Extracts text and page numbers from PDF files during ingestion.', why: 'Pure Python, no native dependencies, page-level citations.' },
  { name: 'python-docx', category: 'Data and retrieval', version: '1.1+', role: 'Reads paragraphs and headings from DOCX files.', why: 'Lightweight parser for Word documents without Office installed.' },
  { name: 'BeautifulSoup', category: 'Data and retrieval', version: '4.12+', role: 'Strips HTML to text during normalisation.', why: 'Tolerant parser for messy real-world HTML.' },
  { name: 'jsonschema', category: 'Security and policy', version: '4.x', role: 'Checks tool arguments and outputs against declared JSON schemas.', why: 'Rejects malformed tool calls before policy or execution.' },
  { name: 'pytest', category: 'Delivery and testing', version: '8.x', role: 'Unit and integration tests for the backend.', why: 'Simple fixtures and parametrised tests for agent and policy logic.' },
  { name: 'Azure OpenAI (chat and embeddings)', category: 'LLM and embeddings', version: 'API 2024-06', role: 'Hosted chat models for agents and embedding models for knowledge search.', why: 'Enterprise data controls, regional deployment and private networking.' },
  { name: 'Azure Container Apps', category: 'Cloud (Azure)', version: 'managed', role: 'Runs the API, UI and worker containers with scaling rules.', why: 'Serverless containers with KEDA scaling and no cluster to operate.' },
  { name: 'Azure Database for PostgreSQL Flexible Server', category: 'Cloud (Azure)', version: '16 with pgvector', role: 'Managed PostgreSQL that hosts relational data and vectors.', why: 'Backups, high availability and pgvector extension support.' },
  { name: 'Azure Key Vault', category: 'Cloud (Azure)', version: 'managed', role: 'Stores provider keys and database secrets; the browser never receives them.', why: 'Central secret storage with rotation and access audit.' },
  { name: 'Azure Container Registry', category: 'Cloud (Azure)', version: 'managed', role: 'Stores the built container images.', why: 'Private registry close to Container Apps for fast pulls.' },
  { name: 'Docker and Docker Compose', category: 'Delivery and testing', version: 'Compose v2', role: 'Runs PostgreSQL, Redis, OPA, API and UI together locally.', why: 'One command brings up the whole platform with the same service names as production.' },
  { name: 'React 18', category: 'Frontend', version: '18.3', role: 'Component model for Agent Studio.', why: 'Mature ecosystem and concurrent rendering for live run streams.' },
  { name: 'TypeScript', category: 'Frontend', version: '5.6', role: 'Typed API contract and components.', why: 'Catches contract drift between the UI and the OpenAPI document.' },
  { name: 'Vite', category: 'Frontend', version: '5.4', role: 'Dev server, production build and the API proxy to FastAPI.', why: 'Fast builds; same-origin proxy keeps tokens away from cross-site requests.' },
  { name: 'react-router', category: 'Frontend', version: '6.28', role: 'Client-side routes, nested layouts and permission guards.', why: 'Deep links to runs and agents, with a layout shared by every page.' },
  { name: 'Vitest', category: 'Delivery and testing', version: '2.1', role: 'Unit tests for UI helpers, the quiz scorer and the SSE parser.', why: 'Runs on the Vite pipeline with the same configuration.' },
  { name: 'Swagger UI and OpenAPI 3.1', category: 'Backend API', version: 'OpenAPI 3.1', role: 'Interactive API documentation at /docs and the machine-readable /openapi.json.', why: 'Contract first: clients and the API Reference page read the same document.' },
];

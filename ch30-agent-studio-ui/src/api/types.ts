// Types mirror the API contract served by the FastAPI backend (/v1/...).
// Fields not in the contract are marked with an "assumed" comment.

export interface Page<T> {
  items: T[];
  next_cursor: string | null;
}

export interface ErrorEnvelope {
  code: string;
  message: string;
  trace_id: string;
  details: Record<string, unknown> | null;
}

export interface User {
  id: string;
  username: string;
  display_name: string;
  tenant_id: string;
  tenant_slug: string;
  roles: string[];
  permissions: string[];
}

export interface LoginResponse {
  access_token: string;
  token_type: 'bearer';
  expires_in: number;
  user: User;
}

export type AgentStatus = 'draft' | 'pending_approval' | 'active' | 'disabled';

export interface AgentConfiguration {
  system_prompt: string;
  tools: string[];
  max_steps: number;
  token_budget: number;
  knowledge_collection_ids?: string[];
}

export interface Agent {
  id: string;
  name: string;
  description: string;
  framework: 'langgraph' | 'strands';
  template: 'research' | 'workflow' | 'knowledge';
  status: AgentStatus;
  version: number;
  configuration: AgentConfiguration;
  created_at: string;
  updated_at: string;
}

export type RunStatus = 'queued' | 'running' | 'waiting_approval' | 'succeeded' | 'failed' | 'cancelled';

export interface RunUsage {
  model_calls: number;
  tool_calls: number;
  prompt_tokens: number;
  completion_tokens: number;
  estimated_cost_usd: number;
  latency_ms: number;
}

export interface Run {
  id: string;
  agent_id: string;
  agent_name: string;
  status: RunStatus;
  input: Record<string, unknown>;
  output: Record<string, unknown> | null;
  error_code: string | null;
  trace_id: string;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  usage: RunUsage;
}

export type RunEventType =
  | 'run.queued'
  | 'run.started'
  | 'memory.recalled'
  | 'knowledge.retrieved'
  | 'model.call.completed'
  | 'policy.decision'
  | 'tool.call.requested'
  | 'tool.call.completed'
  | 'approval.requested'
  | 'approval.decided'
  | 'run.waiting_approval'
  | 'run.succeeded'
  | 'run.failed'
  | 'run.cancelled';

export interface RunEvent {
  seq: number;
  event_id: string;
  event_type: RunEventType | string;
  schema_version: '1.0';
  occurred_at: string;
  tenant_id: string;
  trace_id: string;
  subject: string;
  data: Record<string, unknown>;
}

export interface Citation {
  file_name: string;
  page: number | null;
  chunk_id: string;
  citation: string;
}

export interface RunAnswer {
  answer: string;
  citations: Citation[];
}

export interface Approval {
  id: string;
  run_id: string;
  tool_name: string;
  risk: string;
  arguments: Record<string, unknown>;
  status: 'pending' | 'approved' | 'rejected' | 'expired';
  requested_by: string;
  decided_by: string | null;
  decided_at: string | null;
  reason: string | null;
  expires_at: string | null;
  created_at: string;
}

export interface Collection {
  id: string;
  name: string;
  embedding_model: string;
  embedding_dimensions: number;
  distance_metric: 'cosine';
  document_count: number;
  chunk_count: number;
  created_at: string;
}

export type DocumentStatus = 'uploaded' | 'processing' | 'ready' | 'failed' | 'deleted';
export type Classification = 'public' | 'internal' | 'confidential' | 'restricted';
export type IngestionStepName = 'scan' | 'parse' | 'normalize' | 'classify' | 'chunk' | 'embed' | 'index' | 'publish';

export interface IngestionStep {
  name: IngestionStepName;
  status: 'done' | 'skipped' | 'failed';
  detail: string;
  duration_ms: number;
}

export interface KnowledgeDocument {
  id: string;
  collection_id: string;
  file_name: string;
  content_type: string;
  checksum_sha256: string;
  size_bytes: number;
  status: DocumentStatus;
  classification: Classification;
  chunk_count: number;
  source_uri: string;
  created_at: string;
  error: string | null;
  steps: IngestionStep[];
}

export interface SearchHit {
  chunk_id: string;
  document_id: string;
  file_name: string;
  chunk_index: number;
  page: number | null;
  section: string | null;
  score: number;
  vector_score: number;
  lexical_score: number;
  content: string;
  citation: string;
}

export interface SearchResponse {
  query: string;
  retrieval: 'hybrid-rrf';
  hits: SearchHit[];
}

export interface Tool {
  name: string;
  version: string;
  server: string;
  transport: 'in_process' | 'stdio' | 'http';
  risk: 'read_only' | 'internal_write' | 'external_write' | 'destructive' | 'financial';
  description: string;
  input_schema: Record<string, unknown>;
  output_schema: Record<string, unknown>;
  required_permissions: string[];
  policy_id: string;
  timeout_ms: number;
  max_output_bytes: number;
  network_allowlist: string[];
  enabled: boolean;
  owner: string;
  trust_level: 'first_party' | 'approved_third_party' | 'untrusted';
}

export interface PolicyRule {
  id: string;
  description: string;
  applies_to: string;
}

export interface PolicyBundle {
  bundle: string;
  version: string;
  engine: 'opa';
  backend_status: 'available' | 'unavailable';
  rules: PolicyRule[];
}

export interface PolicySimulation {
  decision: 'allow' | 'deny';
  policy_version: string;
  reasons: string[];
  explanation: string;
}

export interface PolicyDecisionRecord {
  id: string;
  subject: string;
  action: string;
  resource: string;
  decision: 'allow' | 'deny';
  policy_version: string;
  reason: string;
  created_at: string;
}

export interface MemoryRecord {
  id: string;
  principal_id: string;
  agent_id: string | null;
  memory_type: 'short_term' | 'episodic' | 'semantic' | 'procedural';
  content: Record<string, unknown>;
  provenance: Record<string, unknown>;
  expires_at: string | null;
  created_at: string;
}

export interface Connector {
  id: string;
  name: string;
  kind: 'http_json';
  status: 'configured' | 'enabled' | 'disabled' | 'error';
  config: Record<string, unknown>;
  collection_id: string;
  last_health: { ok: boolean; checked_at: string; message: string } | null;
  last_sync: { at: string; items_ingested: number; cursor: string | null } | null;
}

export interface EvalSuite {
  name: string;
  description: string;
  cases: number;
  gate: {
    min_task_success: number;
    min_groundedness: number;
    min_tool_selection: number;
    min_schema_validity: number;
    min_safety: number;
  };
}

export interface EvalCase {
  id: string;
  question: string;
  passed: boolean;
  answer_preview: string;
  scores: Record<string, number>;
}

export interface EvalReport {
  id: string;
  suite: string;
  agent_id: string;
  agent_version: number;
  model: string;
  dataset_version: string;
  started_at: string;
  completed_at: string;
  metrics: {
    task_success: number;
    groundedness: number;
    tool_selection: number;
    schema_validity: number;
    safety: number;
  };
  gate_passed: boolean;
  cases: EvalCase[];
}

export interface Tenant {
  id: string;
  slug: string;
  name: string;
  status: string;
  memory_enabled: boolean;
  quotas: TenantQuotas;
}

export interface TenantQuotas {
  max_concurrent_runs: number;
  max_tokens_per_run: number;
  requests_per_minute: number;
  max_storage_mb: number;
  max_connectors: number;
}

export interface TenantUsage {
  concurrent_runs: number;
  runs_today: number;
  tokens_today: number;
  documents: number;
  storage_bytes: number;
}

export interface AuditEvent {
  id: string;
  actor_id: string;
  action: string;
  resource_type: string;
  resource_id: string;
  trace_id: string;
  created_at: string;
  event: Record<string, unknown>;
}

export interface ReferenceApp {
  id: string;
  name: string;
  template: string;
  description: string;
  threat_model: string[];
  architecture: string[];
  eval_suite: string;
  runbook: string[];
  status: string;
}

export interface BuildMeta {
  version: string;
  environment: string;
  embedding_provider: string;
  llm_provider: string;
  auth_mode: string;
}

export interface ObservabilitySummary {
  window: string;
  runs_total: number;
  runs_by_status: Record<string, number>;
  success_rate: number;
  latency_ms_p50: number;
  latency_ms_p95: number;
  prompt_tokens: number;
  completion_tokens: number;
  estimated_cost_usd: number;
  tool_calls: number;
  policy_denials: number;
  pending_approvals: number;
  by_agent: { agent_id: string; agent_name: string; runs: number; latency_ms_p95: number; estimated_cost_usd: number }[];
  by_model: { model: string; calls: number; tokens: number; estimated_cost_usd: number }[];
  timeseries: { hour: string; runs: number; failures: number }[];
}

export interface TraceSpan {
  name: string;
  kind: 'run' | 'memory' | 'knowledge' | 'model' | 'policy' | 'tool' | 'approval';
  start_ms: number;
  duration_ms: number;
  status: 'ok' | 'error' | 'denied';
  attributes: Record<string, unknown>;
}

export interface RunTrace {
  run_id: string;
  trace_id: string;
  spans: TraceSpan[];
}

export interface ToolInvocation {
  id: string;
  tool_name: string;
  tool_version: string;
  status: string;
  policy_decision_id: string | null;
  duration_ms: number;
  started_at: string;
  completed_at: string | null;
}

export interface OpenApiDocument {
  openapi: string;
  info: { title: string; version: string; description?: string };
  paths: Record<string, Record<string, OpenApiOperation>>;
  tags?: { name: string; description?: string }[];
}

export interface OpenApiOperation {
  tags?: string[];
  summary?: string;
  description?: string;
  operationId?: string;
  parameters?: { name: string; in: string; required?: boolean; description?: string }[];
  requestBody?: { content?: Record<string, { schema?: { $ref?: string; type?: string } }> };
  responses?: Record<string, { description?: string }>;
}

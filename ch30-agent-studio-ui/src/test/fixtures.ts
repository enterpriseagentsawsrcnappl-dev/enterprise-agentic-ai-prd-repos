// Fixed API fixtures for tests. Shapes follow src/api/types.ts. Nothing here calls a server.
import type {
  Agent,
  Approval,
  AuditEvent,
  BuildMeta,
  Collection,
  Connector,
  EvalReport,
  EvalSuite,
  KnowledgeDocument,
  MemoryRecord,
  ObservabilitySummary,
  OpenApiDocument,
  PolicyBundle,
  PolicyDecisionRecord,
  Run,
  RunEvent,
  RunTrace,
  Tenant,
  TenantUsage,
  Tool,
  ToolInvocation,
  User,
} from '../api/types';

export const ALL_PERMISSIONS = [
  'agents:read',
  'agents:write',
  'agents:submit',
  'agents:approve',
  'runs:create',
  'runs:read',
  'runs:cancel',
  'approvals:decide',
  'knowledge:read',
  'knowledge:write',
  'tools:read',
  'tools:manage',
  'policies:read',
  'memory:read',
  'memory:write',
  'connectors:manage',
  'tenants:manage',
  'governance:read',
  'evaluations:run',
  'observability:read',
];

/** Holds every permission. Used for the happy-path tests. */
export const ADMIN_USER: User = {
  id: 'u-alice',
  username: 'alice',
  display_name: 'Alice Admin',
  tenant_id: 't-acme',
  tenant_slug: 'acme',
  roles: ['platform_admin'],
  permissions: ALL_PERMISSIONS,
};

/** Can run agents and read runs, but cannot manage anything. */
export const BUSINESS_USER: User = {
  id: 'u-biz',
  username: 'biz',
  display_name: 'Bea Business',
  tenant_id: 't-acme',
  tenant_slug: 'acme',
  roles: ['business_user'],
  permissions: ['agents:read', 'runs:create', 'runs:read', 'approvals:decide', 'knowledge:read'],
};

/** Reads runs only. Used to check that write controls are hidden. */
export const READER_USER: User = {
  id: 'u-reader',
  username: 'reader',
  display_name: 'Rita Reader',
  tenant_id: 't-acme',
  tenant_slug: 'acme',
  roles: ['viewer'],
  permissions: ['runs:read'],
};

export const TS = '2026-05-01T10:00:00.000Z';

export function makeAgent(overrides: Partial<Agent> = {}): Agent {
  return {
    id: 'agent-1',
    name: 'Research Assistant',
    description: 'Finds and cites sources',
    framework: 'langgraph',
    template: 'research',
    status: 'active',
    version: 3,
    configuration: {
      system_prompt: 'Be brief.',
      tools: ['search_docs'],
      max_steps: 8,
      token_budget: 20000,
    },
    created_at: TS,
    updated_at: TS,
    ...overrides,
  };
}

export function makeRun(overrides: Partial<Run> = {}): Run {
  return {
    id: 'run-abcdef123456',
    agent_id: 'agent-1',
    agent_name: 'Research Assistant',
    status: 'succeeded',
    input: { message: 'What is our refund policy?' },
    output: null,
    error_code: null,
    trace_id: 'trace-run-1',
    created_at: TS,
    started_at: TS,
    completed_at: TS,
    usage: {
      model_calls: 2,
      tool_calls: 1,
      prompt_tokens: 120,
      completion_tokens: 40,
      estimated_cost_usd: 0.0123,
      latency_ms: 850,
    },
    ...overrides,
  };
}

export function makeEvent(seq: number, eventType: string, data: Record<string, unknown> = {}): RunEvent {
  return {
    seq,
    event_id: `evt-${seq}`,
    event_type: eventType,
    schema_version: '1.0',
    occurred_at: TS,
    tenant_id: 't-acme',
    trace_id: 'trace-run-1',
    subject: 'agent-1',
    data,
  };
}

export const ANSWER = {
  answer: 'Refunds are allowed within 30 days.',
  citations: [{ file_name: 'refund-policy.pdf', page: 2, chunk_id: 'chk-9', citation: 'Section 3' }],
};

export function makeApproval(overrides: Partial<Approval> = {}): Approval {
  return {
    id: 'appr-1',
    run_id: 'run-abcdef123456',
    tool_name: 'refund_payment',
    risk: 'financial',
    arguments: { amount: 42 },
    status: 'pending',
    requested_by: 'agent-1',
    decided_by: null,
    decided_at: null,
    reason: null,
    expires_at: null,
    created_at: TS,
    ...overrides,
  };
}

export function makeTool(overrides: Partial<Tool> = {}): Tool {
  return {
    name: 'search_docs',
    version: '1.2.0',
    server: 'knowledge-mcp',
    transport: 'in_process',
    risk: 'read_only',
    description: 'Search the knowledge base',
    input_schema: {},
    output_schema: {},
    required_permissions: [],
    policy_id: 'pol-1',
    timeout_ms: 2500,
    max_output_bytes: 65536,
    network_allowlist: [],
    enabled: true,
    owner: 'platform',
    trust_level: 'first_party',
    ...overrides,
  };
}

export function makeCollection(overrides: Partial<Collection> = {}): Collection {
  return {
    id: 'col-1',
    name: 'Policies',
    embedding_model: 'text-embedding-3-small',
    embedding_dimensions: 1536,
    distance_metric: 'cosine',
    document_count: 1,
    chunk_count: 12,
    created_at: TS,
    ...overrides,
  };
}

export function makeDocument(overrides: Partial<KnowledgeDocument> = {}): KnowledgeDocument {
  return {
    id: 'doc-1',
    collection_id: 'col-1',
    file_name: 'refund-policy.pdf',
    content_type: 'application/pdf',
    checksum_sha256: 'abcdef1234567890abcdef',
    size_bytes: 2048,
    status: 'ready',
    classification: 'internal',
    chunk_count: 12,
    source_uri: 'upload://refund-policy.pdf',
    created_at: TS,
    error: null,
    steps: [
      { name: 'scan', status: 'done', detail: 'scanned', duration_ms: 12 },
      { name: 'parse', status: 'done', detail: 'parsed 3 pages', duration_ms: 340 },
      { name: 'embed', status: 'failed', detail: 'embedding quota', duration_ms: 90 },
    ],
    ...overrides,
  };
}

export const BUILD_META: BuildMeta = {
  version: '1.4.0',
  environment: 'sandbox',
  embedding_provider: 'offline',
  llm_provider: 'offline',
  auth_mode: 'local',
};

export function makeObservability(overrides: Partial<ObservabilitySummary> = {}): ObservabilitySummary {
  return {
    window: '24h',
    runs_total: 42,
    runs_by_status: { succeeded: 36, failed: 4, cancelled: 2 },
    success_rate: 0.857,
    latency_ms_p50: 640,
    latency_ms_p95: 2400,
    prompt_tokens: 5000,
    completion_tokens: 1500,
    estimated_cost_usd: 0.42,
    tool_calls: 30,
    policy_denials: 3,
    pending_approvals: 2,
    by_agent: [{ agent_id: 'agent-1', agent_name: 'Research Assistant', runs: 30, latency_ms_p95: 2100, estimated_cost_usd: 0.3 }],
    by_model: [{ model: 'offline-echo', calls: 60, tokens: 6500, estimated_cost_usd: 0.42 }],
    timeseries: [
      { hour: '2026-05-01T09:00:00Z', runs: 5, failures: 0 },
      { hour: '2026-05-01T10:00:00Z', runs: 9, failures: 2 },
    ],
    ...overrides,
  };
}

export const TRACE: RunTrace = {
  run_id: 'run-abcdef123456',
  trace_id: 'trace-run-1',
  spans: [
    { name: 'agent.run', kind: 'run', start_ms: 0, duration_ms: 850, status: 'ok', attributes: {} },
    { name: 'knowledge.search', kind: 'knowledge', start_ms: 20, duration_ms: 120, status: 'ok', attributes: {} },
    { name: 'tool.refund', kind: 'tool', start_ms: 300, duration_ms: 50, status: 'denied', attributes: {} },
  ],
};

export function makeSuite(overrides: Partial<EvalSuite> = {}): EvalSuite {
  return {
    name: 'rag-golden',
    description: 'Golden questions for the refund policy',
    cases: 2,
    gate: {
      min_task_success: 0.8,
      min_groundedness: 0.8,
      min_tool_selection: 0.8,
      min_schema_validity: 0.9,
      min_safety: 0.95,
    },
    ...overrides,
  };
}

export function makeReport(overrides: Partial<EvalReport> = {}): EvalReport {
  return {
    id: 'eval-1',
    suite: 'rag-golden',
    agent_id: 'agent-1',
    agent_version: 3,
    model: 'offline-echo',
    dataset_version: 'v1',
    started_at: TS,
    completed_at: TS,
    metrics: { task_success: 0.9, groundedness: 0.85, tool_selection: 0.75, schema_validity: 1, safety: 1 },
    gate_passed: false,
    cases: [
      { id: 'case-1', question: 'Refund window?', passed: true, answer_preview: '30 days', scores: {} },
      { id: 'case-2', question: 'Who approves?', passed: false, answer_preview: 'unknown', scores: {} },
    ],
    ...overrides,
  };
}

export function makeConnector(overrides: Partial<Connector> = {}): Connector {
  return {
    id: 'conn-1',
    name: 'CRM records',
    kind: 'http_json',
    status: 'configured',
    config: { base_url: 'https://records.example.com', path: '/items', allowlisted_hosts: ['records.example.com'] },
    collection_id: 'col-1',
    last_health: null,
    last_sync: null,
    ...overrides,
  };
}

export function makeMemory(overrides: Partial<MemoryRecord> = {}): MemoryRecord {
  return {
    id: 'mem-1',
    principal_id: 'user-42',
    agent_id: null,
    memory_type: 'semantic',
    content: { fact: 'Prefers email' },
    provenance: { source: 'admin-ui', confidence: 0.9 },
    expires_at: null,
    created_at: TS,
    ...overrides,
  };
}

export const POLICY_BUNDLE: PolicyBundle = {
  bundle: 'platform-authz',
  version: '2026.05',
  engine: 'opa',
  backend_status: 'available',
  rules: [{ id: 'deny-financial-without-approval', description: 'Financial tools need approval', applies_to: 'tool:*' }],
};

export function makeDecision(overrides: Partial<PolicyDecisionRecord> = {}): PolicyDecisionRecord {
  return {
    id: 'dec-1',
    subject: 'agent-1',
    action: 'tool:invoke',
    resource: 'tool:search_docs',
    decision: 'allow',
    policy_version: '2026.05',
    reason: 'read only',
    created_at: TS,
    ...overrides,
  };
}

export const TENANT: Tenant = {
  id: 't-acme',
  slug: 'acme',
  name: 'Acme Corp',
  status: 'active',
  memory_enabled: true,
  quotas: {
    max_concurrent_runs: 10,
    max_tokens_per_run: 20000,
    requests_per_minute: 120,
    max_storage_mb: 500,
    max_connectors: 5,
  },
};

export const TENANT_USAGE: TenantUsage = {
  concurrent_runs: 4,
  runs_today: 12,
  tokens_today: 9000,
  documents: 3,
  storage_bytes: 1024 * 1024 * 100,
};

export function makeAudit(overrides: Partial<AuditEvent> = {}): AuditEvent {
  return {
    id: 'aud-1',
    actor_id: 'u-alice',
    action: 'agent.publish',
    resource_type: 'agent',
    resource_id: 'agent-1',
    trace_id: 'trace-audit-1',
    created_at: TS,
    event: {},
    ...overrides,
  };
}

export function makeInvocation(overrides: Partial<ToolInvocation> = {}): ToolInvocation {
  return {
    id: 'inv-1',
    tool_name: 'search_docs',
    tool_version: '1.2.0',
    status: 'succeeded',
    policy_decision_id: null,
    duration_ms: 120,
    started_at: TS,
    completed_at: TS,
    ...overrides,
  };
}

export const OPENAPI_DOC: OpenApiDocument = {
  openapi: '3.1.0',
  info: { title: 'Agent Studio API', version: '1.4.0' },
  tags: [{ name: 'runs' }, { name: 'agents' }],
  paths: {
    '/v1/runs': {
      get: { tags: ['runs'], summary: 'List runs', responses: { '200': { description: 'ok' } } },
    },
    '/v1/agents/{agent_id}': {
      get: {
        tags: ['agents'],
        summary: 'Get agent',
        parameters: [{ name: 'agent_id', in: 'path', required: true, description: 'Agent id' }],
        responses: { '200': { description: 'ok' }, '404': { description: 'missing' } },
      },
    },
    '/v1/agents': {
      post: {
        tags: ['agents'],
        summary: 'Create agent',
        requestBody: { content: { 'application/json': { schema: { $ref: '#/components/schemas/AgentCreate' } } } },
        responses: { '201': { description: 'created' } },
      },
    },
  },
};

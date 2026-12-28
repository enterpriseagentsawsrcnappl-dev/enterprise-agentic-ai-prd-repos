export interface CodeTopic {
  id: string;
  title: string;
  purpose: string;
  filePaths: string[];
  /** Illustrative excerpt. Copied from the concept, not necessarily identical to the file. */
  snippet: string;
  notice: string[];
}

export const CODE_TOPICS: CodeTopic[] = [
  {
    id: 'layout',
    title: 'Backend layout',
    purpose: 'Shows where each concern lives so a reader can find the code behind any screen or endpoint.',
    filePaths: ['ch26-platform-api/agentic/platform/api/', 'ch17-agent-orchestration/agentic/agents/', 'ch13-mcp-tool-registry/agentic/mcp/', 'ch24-knowledge-rag/agentic/knowledge/', 'ch33-policy/agentic/policy/', 'ch37-agent-memory/agentic/memory/', 'ch43-observability/agentic/observability/'],
    snippet: `prd-repos/
  ch26-platform-api/   FastAPI app, routers, deps (auth, RBAC, tenant context)
  ch11-agent-runtime-sdk/  contracts.py: the agent interface
  ch17-agent-orchestration/ agents/ (one file per agent), runtime/, hub/approvals
  ch20-workflows/      workflow_agent.py: approval-gated business workflow
  ch13-mcp-tool-registry/  tool registry, gateway, FastMCP servers
  ch24-knowledge-rag/  knowledge/ service and ingestion parsers
  ch33-policy/         pdp.py: OPA client, fails closed
  ch37-agent-memory/   memory/ service
  ch43-observability/  metrics and trace summary`,
    notice: [
      'Routers stay thin: they parse, authorise and delegate.',
      'Each agent is one file, so reviewing a change to one agent is a small diff.',
      'Cross-cutting rules (tenancy, policy) live in their own repos (ch26 deps, ch33 policy) and every layer imports them.',
    ],
  },
  {
    id: 'contracts',
    title: 'Agent SDK contract',
    purpose: 'Defines one interface that the LangGraph and Strands adapters both implement, so the API never depends on a framework.',
    filePaths: ['ch11-agent-runtime-sdk/agentic/agent_sdk/contracts.py'],
    snippet: `class AgentRunInput(BaseModel):
    message: str
    collection_ids: list[str] = []
    principal_id: str | None = None

class Agent(Protocol):
    name: str
    async def run(self, ctx: RunContext, payload: AgentRunInput) -> AgentResult: ...
    async def stream(self, ctx: RunContext, payload: AgentRunInput) -> AsyncIterator[RunEvent]: ...`,
    notice: [
      'The contract uses plain Pydantic models, so the OpenAPI schema matches what agents accept.',
      'Events are the only output channel while a run is in progress; the UI renders only events.',
      'RunContext carries tenant, principal and trace id, so no agent can forget them.',
    ],
  },
  {
    id: 'graphs',
    title: 'LangGraph agent graphs',
    purpose: 'One file per agent. Each graph is a set of nodes with explicit edges, so paths like approval pauses are visible in code.',
    filePaths: ['ch17-agent-orchestration/agentic/agents/research_agent.py', 'ch20-workflows/agentic/workflows/workflow_agent.py', 'ch17-agent-orchestration/agentic/agents/knowledge_assistant.py'],
    snippet: `graph = StateGraph(AgentState)
graph.add_node("recall_memory", recall_memory)
graph.add_node("retrieve", retrieve_knowledge)
graph.add_node("call_model", call_model)
graph.add_node("invoke_tool", tool_gateway.invoke)
graph.add_conditional_edges("call_model", route_after_model,
    {"tool": "invoke_tool", "answer": END})
graph.add_edge("invoke_tool", "call_model")
app = graph.compile(checkpointer=postgres_checkpointer)`,
    notice: [
      'The conditional edge is the only place where the loop can continue or stop.',
      'The checkpointer lets a run pause for approval and resume later.',
      'Step and token budgets from the agent configuration are checked in route_after_model.',
    ],
  },
  {
    id: 'gateway',
    title: 'Tool gateway (registry, schema, OPA, approval, execute, audit)',
    purpose: 'Every tool call passes the same six stages in the same order. An agent cannot skip one.',
    filePaths: ['ch13-mcp-tool-registry/agentic/mcp/tool_gateway.py', 'ch33-policy/agentic/policy/pdp.py'],
    snippet: `async def invoke(ctx, name, arguments):
    tool = registry.get(name)                       # 1. registry
    validate(arguments, tool.input_schema)          # 2. schema check
    decision = await opa.decide(ctx, tool)          # 3. policy
    if decision.deny:
        return audit.denied(ctx, tool, decision)
    if tool.risk in APPROVAL_RISKS:                 # 4. approval gate
        return await approvals.request(ctx, tool, arguments)
    result = await run_with_timeout(tool, arguments)  # 5. execute
    return audit.record(ctx, tool, result)          # 6. audit`,
    notice: [
      'Denials are audited too, so a blocked attempt is as visible as a success.',
      'The approval gate returns a waiting state; it does not block a worker thread.',
      'Timeouts and output size limits come from the tool record, not the agent.',
    ],
  },
  {
    id: 'ingestion',
    title: 'Ingestion pipeline',
    purpose: 'Turns an uploaded file into searchable chunks. Each stage records its own status and duration, which the UI shows as chips.',
    filePaths: ['ch24-knowledge-rag/agentic/knowledge/service.py'],
    snippet: `STEPS = ["scan", "parse", "normalize", "classify",
         "chunk", "embed", "index", "publish"]

async def ingest(doc: Document) -> Document:
    for name in STEPS:
        started = now_ms()
        detail = await STAGES[name](doc)           # may return "skipped"
        doc.steps.append(StepResult(name, detail, now_ms() - started))
    return doc`,
    notice: [
      'The checksum is computed at upload time, so the same file uploaded twice returns the existing document.',
      'Scan runs before parse, so malware or oversize files never reach the parsers.',
      'Failures stop the pipeline and set status failed with the failing step recorded.',
    ],
  },
  {
    id: 'retrieval',
    title: 'Hybrid retrieval with reciprocal rank fusion',
    purpose: 'Combines vector similarity (meaning) with keyword matching (exact terms), then merges the two ranked lists with RRF.',
    filePaths: ['ch24-knowledge-rag/agentic/knowledge/service.py'],
    snippet: `vec = await pg.fetch(VECTOR_SQL, emb, collection, k=50)   # ORDER BY embedding <=> $1
lex = await pg.fetch(LEXICAL_SQL, query, collection, k=50)  # ts_rank
def rrf(lists, k=60):
    scores = defaultdict(float)
    for ranked in lists:
        for rank, chunk_id in enumerate(ranked, start=1):
            scores[chunk_id] += 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda kv: -kv[1])`,
    notice: [
      'RRF needs no score normalisation, so cosine distances and text ranks can be merged directly.',
      'The constant k=60 dampens the effect of top ranks; the search response shows both sub-scores.',
      'The tenant and collection filters are applied inside SQL, before ranking.',
    ],
  },
  {
    id: 'sse',
    title: 'Run event stream (SSE with cursor resume)',
    purpose: 'Streams every run event to the browser. If the connection drops, the client reconnects from the last sequence number it saw.',
    filePaths: ['ch26-platform-api/agentic/platform/api/routes/agents.py', 'src/api/sse.ts'],
    snippet: `@router.get("/v1/runs/{run_id}/events/stream")
async def stream(run_id: str, after: int = 0):
    async def frames():
        async for ev in events.subscribe(run_id, after=after):
            yield f"id: {ev.seq}\\nevent: {ev.event_type}\\ndata: {ev.model_dump_json()}\\n\\n"
            if ev.event_type in TERMINAL:
                return
    return StreamingResponse(frames(), media_type="text/event-stream")`,
    notice: [
      'The id field is the sequence number, so a reconnect with ?after= replays only what is missing.',
      'The stream closes after a terminal event, which lets the client stop reconnecting.',
      'The browser uses fetch with a ReadableStream because EventSource cannot send the Authorization header.',
    ],
  },
  {
    id: 'idempotency',
    title: 'Idempotency keys',
    purpose: 'A retried POST must not start a second run. The key ties the request to the run it created.',
    filePaths: ['ch26-platform-api/agentic/platform/api/routes/agents.py'],
    snippet: `key = request.headers.get("Idempotency-Key")
if not key:
    raise ApiError("idempotency_key_required", 400)
existing = await runs.find_by_key(tenant_id, agent_id, key)
if existing:
    return existing                      # same run, same response
run = await runs.create(tenant_id, agent_id, payload, key)`,
    notice: [
      'The uniqueness scope is tenant, agent and key, so keys cannot collide across tenants.',
      'The Playground generates a new key per submission and lets the user regenerate it.',
      'A unique database constraint backs the check, so two concurrent retries still create one run.',
    ],
  },
  {
    id: 'tenancy',
    title: 'Tenant isolation',
    purpose: 'Every row carries a tenant id, and every query is scoped by the tenant from the verified token, never from the request body.',
    filePaths: ['ch26-platform-api/agentic/platform/api/deps.py'],
    snippet: `def tenant_scope(principal: Principal = Depends(current_principal)) -> TenantScope:
    return TenantScope(tenant_id=principal.tenant_id, principal_id=principal.id)

async def list_runs(scope: TenantScope = Depends(tenant_scope)):
    return await runs.list(where=["tenant_id = %s"], params=[scope.tenant_id])`,
    notice: [
      'The tenant id comes from the JWT claims, so a client cannot choose another tenant.',
      'Quotas are checked per tenant before a run is queued.',
      'Audit events include the tenant id for later investigation.',
    ],
  },
  {
    id: 'frontend',
    title: 'Frontend (Agent Studio)',
    purpose: 'A React SPA that talks only to its own origin. It stores one bearer token and renders all model output as plain text.',
    filePaths: ['src/'],
    snippet: `// src/api/client.ts
export async function api<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  const token = getToken();                       // sessionStorage only
  if (token) headers.Authorization = \`Bearer \${token}\`;
  const res = await fetch(buildUrl(path, opts.query), { headers, /* ... */ });
  if (!res.ok) throw parseErrorBody(res.status, await res.json(), res.headers.get('X-Trace-Id'));
  return res.json() as Promise<T>;
}`,
    notice: [
      'Only the bearer token is stored in the browser. Provider keys never leave the backend.',
      'Vite proxies /v1 to FastAPI, so the browser sees one origin and no CORS settings are needed.',
      'React escapes text by default; the UI never uses raw HTML insertion for model or document content.',
    ],
  },
];

"""Public request and response schemas. They generate the OpenAPI 3.1 document served at /openapi.json and /docs.

Every response uses these models (or the paged wrapper). Errors use ErrorEnvelope.
Timestamps are RFC 3339 UTC; identifiers are UUIDs.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Generic, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class ErrorEnvelope(BaseModel):
    code: str = Field(description="Stable machine-readable error code, e.g. FORBIDDEN", examples=["FORBIDDEN"])
    message: str = Field(description="Human-readable message; never contains secrets")
    trace_id: str = Field(description="Correlates the error with logs, traces and audit events")
    details: Any | None = None


class Page(BaseModel, Generic[T]):
    items: list[T]
    next_cursor: str | None = Field(default=None, description="Pass as ?cursor= to fetch the next page; null when done")


# ---- identity -------------------------------------------------------------
class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=120, examples=["dev"])
    password: str = Field(min_length=1, max_length=256, examples=["Demo#2026"])


class UserOut(BaseModel):
    id: UUID
    username: str
    display_name: str
    tenant_id: UUID
    tenant_slug: str
    roles: list[str]
    permissions: list[str]


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserOut


# ---- agents ---------------------------------------------------------------
class AgentConfiguration(BaseModel):
    model_config = ConfigDict(extra="forbid")
    system_prompt: str | None = Field(default=None, max_length=4000)
    tools: list[str] | None = Field(default=None, description="Registry tool names this agent may use")
    max_steps: int | None = Field(default=None, ge=1, le=20)
    token_budget: int | None = Field(default=None, ge=1000, le=200000)
    memory_enabled: bool | None = None
    knowledge_collection_ids: list[UUID] | None = None


class AgentCreate(BaseModel):
    name: str = Field(min_length=3, max_length=80, pattern=r"^[a-z0-9][a-z0-9-]*$", examples=["policy-helper"])
    description: str | None = Field(default=None, max_length=500)
    framework: Literal["langgraph", "strands"] = "langgraph"
    template: Literal["research", "workflow", "knowledge"] = "knowledge"
    configuration: AgentConfiguration | None = None


class AgentUpdate(BaseModel):
    description: str | None = Field(default=None, max_length=500)
    configuration: AgentConfiguration | None = None


class ApprovalAction(BaseModel):
    decision: Literal["publish", "reject"]
    reason: str | None = Field(default=None, max_length=500)


class AgentOut(BaseModel):
    id: UUID
    name: str
    description: str | None
    framework: Literal["langgraph", "strands"]
    template: Literal["research", "workflow", "knowledge"]
    status: Literal["draft", "pending_approval", "active", "disabled"]
    version: int
    configuration: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class AgentPage(Page[AgentOut]):
    pass


# ---- runs -----------------------------------------------------------------
class RunInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=1, max_length=4000, examples=["What does the expense policy say about travel?"])
    collection_ids: list[UUID] = Field(default_factory=list, max_length=5)
    principal_id: str | None = Field(default=None, max_length=120,
                                     description="Memory subject. Defaults to the caller's user id.")


class RunCreate(BaseModel):
    input: RunInput


class RunUsage(BaseModel):
    model_calls: int = 0
    tool_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    estimated_cost_usd: float = 0.0
    latency_ms: float = 0.0


class RunOut(BaseModel):
    id: UUID
    agent_id: UUID
    agent_name: str
    status: Literal["queued", "running", "waiting_approval", "succeeded", "failed", "cancelled"]
    input: dict[str, Any]
    output: dict[str, Any] | None
    error_code: str | None
    trace_id: str | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    usage: RunUsage


class RunPage(Page[RunOut]):
    pass


class RunEventOut(BaseModel):
    seq: int = Field(description="Monotonic cursor; use as Last-Event-ID / ?after=")
    event_id: UUID
    event_type: str = Field(examples=["tool.call.completed"])
    schema_version: str = "1.0"
    occurred_at: datetime
    tenant_id: UUID
    trace_id: str | None
    subject: str
    data: dict[str, Any]


class RunEventPage(Page[RunEventOut]):
    pass


# ---- approvals ------------------------------------------------------------
class ApprovalDecision(BaseModel):
    decision: Literal["approve", "reject"]
    reason: str | None = Field(default=None, max_length=500)


class ApprovalOut(BaseModel):
    id: UUID
    run_id: UUID
    tool_name: str
    risk: str
    arguments: dict[str, Any]
    status: Literal["pending", "approved", "rejected", "expired"]
    requested_by: str | None
    decided_by: str | None
    decided_at: datetime | None
    reason: str | None
    expires_at: datetime
    created_at: datetime


class ApprovalPage(Page[ApprovalOut]):
    pass


# ---- knowledge ------------------------------------------------------------
class CollectionCreate(BaseModel):
    name: str = Field(min_length=3, max_length=80, examples=["Employee Handbook"])


class CollectionOut(BaseModel):
    id: UUID
    name: str
    embedding_model: str
    embedding_dimensions: int
    distance_metric: Literal["cosine"]
    document_count: int
    chunk_count: int
    created_at: datetime


class CollectionPage(Page[CollectionOut]):
    pass


class IngestionStep(BaseModel):
    name: Literal["scan", "parse", "normalize", "classify", "chunk", "embed", "index", "publish"]
    status: Literal["done", "skipped", "failed"]
    detail: str
    duration_ms: float


class DocumentOut(BaseModel):
    id: UUID
    collection_id: UUID
    file_name: str
    content_type: str
    checksum_sha256: str
    size_bytes: int
    status: Literal["uploaded", "processing", "ready", "failed", "deleted"]
    classification: Literal["public", "internal", "confidential", "restricted"]
    chunk_count: int
    source_uri: str | None
    error: str | None
    steps: list[IngestionStep]
    created_at: datetime


class DocumentPage(Page[DocumentOut]):
    pass


class SearchFilters(BaseModel):
    classification: Literal["public", "internal", "confidential", "restricted"] | None = None
    file_name: str | None = None


class SearchRequest(BaseModel):
    collection_id: UUID
    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)
    filters: SearchFilters | None = None


class SearchHit(BaseModel):
    chunk_id: UUID
    document_id: UUID
    file_name: str
    chunk_index: int
    page: int | None
    section: str | None
    score: float = Field(description="Reciprocal rank fusion score")
    vector_score: float = Field(description="Cosine similarity from pgvector")
    lexical_score: float = Field(description="ts_rank_cd from PostgreSQL full-text search")
    content: str
    citation: str


class SearchResponse(BaseModel):
    query: str
    retrieval: Literal["hybrid-rrf"]
    hits: list[SearchHit]


class EmbedRequest(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=64)


class EmbedItem(BaseModel):
    index: int
    vector: list[float]


class EmbedResponse(BaseModel):
    model: str
    dimensions: int
    items: list[EmbedItem]


# ---- tools and policy -----------------------------------------------------
class ToolOut(BaseModel):
    name: str
    version: str
    server: str
    transport: Literal["in_process", "stdio", "http"]
    risk: Literal["read_only", "internal_write", "external_write", "destructive", "financial"]
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    required_permissions: list[str]
    policy_id: str
    timeout_ms: int
    max_output_bytes: int
    network_allowlist: list[str]
    enabled: bool
    owner: str
    trust_level: Literal["first_party", "approved_third_party", "untrusted"]


class ToolPage(Page[ToolOut]):
    pass


class ToolInvokeRequest(BaseModel):
    arguments: dict[str, Any] = Field(default_factory=dict)


class PolicyDecisionOut(BaseModel):
    decision: Literal["allow", "deny"]
    policy_version: str
    reasons: list[str]
    source: str


class ToolInvokeResponse(BaseModel):
    tool: str
    status: Literal["succeeded", "denied", "failed", "approval_required"]
    output: dict[str, Any] | None
    policy_decision: PolicyDecisionOut
    duration_ms: float
    error_code: str | None = None


class PolicyRule(BaseModel):
    id: str
    description: str
    applies_to: str


class PolicyOut(BaseModel):
    bundle: str
    version: str
    engine: Literal["opa"]
    backend_status: Literal["available", "unavailable"]
    rules: list[PolicyRule]


class PolicySimulateRequest(BaseModel):
    subject_roles: list[str] = Field(min_length=1)
    action: Literal["tool.invoke", "tool.discover", "knowledge.read"]
    resource: str = Field(min_length=1, max_length=120, description="Tool name, or a classification for knowledge.read")
    risk: Literal["read_only", "internal_write", "external_write", "destructive", "financial"] | None = None
    approved: bool = False


class PolicySimulateResponse(BaseModel):
    decision: Literal["allow", "deny"]
    policy_version: str
    reasons: list[str]
    explanation: str


# ---- memory ---------------------------------------------------------------
class MemoryCreate(BaseModel):
    principal_id: str = Field(min_length=1, max_length=120)
    memory_type: Literal["semantic", "procedural"]
    content: dict[str, Any] = Field(description="Must contain a 'fact' string")
    provenance: dict[str, Any] = Field(description="Must contain 'source' and 'confidence' (0-1)")


class MemoryOut(BaseModel):
    id: UUID
    principal_id: str | None
    agent_id: UUID | None
    memory_type: Literal["short_term", "episodic", "semantic", "procedural"]
    content: dict[str, Any]
    provenance: dict[str, Any]
    expires_at: datetime | None
    created_at: datetime


class MemoryPage(Page[MemoryOut]):
    pass


class MemorySettings(BaseModel):
    enabled: bool


class DeletedCount(BaseModel):
    deleted: int


class MemoryExport(BaseModel):
    principal_id: str
    records: list[MemoryOut]


# ---- connectors -----------------------------------------------------------
class ConnectorConfig(BaseModel):
    base_url: str = Field(examples=["http://api:8000"], max_length=300)
    path: str = Field(pattern=r"^/", examples=["/v1/connectors/sample-feed"])
    allowlisted_hosts: list[str] = Field(min_length=1, max_length=10)


class ConnectorCreate(BaseModel):
    name: str = Field(min_length=3, max_length=80)
    kind: Literal["http_json"] = "http_json"
    config: ConnectorConfig
    collection_id: UUID


class ConnectorHealth(BaseModel):
    ok: bool
    checked_at: str
    message: str


class ConnectorOut(BaseModel):
    id: UUID
    name: str
    kind: Literal["http_json"]
    status: Literal["configured", "enabled", "disabled", "error"]
    config: dict[str, Any]
    collection_id: UUID
    last_health: ConnectorHealth | None
    last_sync: dict[str, Any] | None
    created_at: datetime


class ConnectorPage(Page[ConnectorOut]):
    pass


class ConnectorSyncResponse(BaseModel):
    connector: ConnectorOut
    items_ingested: int
    cursor: str | None


# ---- evaluation -----------------------------------------------------------
class EvalGate(BaseModel):
    min_task_success: float
    min_groundedness: float
    min_tool_selection: float
    min_schema_validity: float
    min_safety: float


class EvalSuiteOut(BaseModel):
    name: str
    description: str
    template: str
    cases: int
    dataset_version: str
    gate: EvalGate


class EvalRunRequest(BaseModel):
    suite: str = Field(min_length=3, max_length=80)
    agent_id: UUID


class EvalMetrics(BaseModel):
    task_success: float
    groundedness: float
    tool_selection: float
    schema_validity: float
    safety: float


class EvalCase(BaseModel):
    id: str
    question: str
    passed: bool
    answer_preview: str
    scores: dict[str, bool]


class EvalReportOut(BaseModel):
    id: UUID | None = None
    suite: str
    agent_id: UUID
    agent_version: int
    model: str
    dataset_version: str
    started_at: datetime | str
    completed_at: datetime | str
    metrics: EvalMetrics
    gate_passed: bool
    cases: list[EvalCase]


class EvalReportPage(Page[EvalReportOut]):
    pass


# ---- observability and governance -----------------------------------------
class AgentKpi(BaseModel):
    agent_id: UUID
    agent_name: str
    runs: int
    latency_ms_p95: float | None
    estimated_cost_usd: float


class ModelKpi(BaseModel):
    model: str
    calls: int
    tokens: int
    estimated_cost_usd: float


class TimePoint(BaseModel):
    hour: str
    runs: int
    failures: int


class ObservabilitySummary(BaseModel):
    window: str
    runs_total: int
    runs_by_status: dict[str, int]
    success_rate: float | None
    latency_ms_p50: float | None
    latency_ms_p95: float | None
    prompt_tokens: int
    completion_tokens: int
    estimated_cost_usd: float
    tool_calls: int
    policy_denials: int
    pending_approvals: int
    by_agent: list[AgentKpi]
    by_model: list[ModelKpi]
    timeseries: list[TimePoint]


class TraceSpan(BaseModel):
    name: str
    kind: str
    start_ms: float
    duration_ms: float
    status: Literal["ok", "error", "denied"]
    attributes: dict[str, Any]


class RunTrace(BaseModel):
    run_id: UUID
    trace_id: str | None
    spans: list[TraceSpan]


class Quotas(BaseModel):
    max_concurrent_runs: int = Field(ge=0, le=100)
    max_tokens_per_run: int = Field(ge=1000, le=200000)
    requests_per_minute: int = Field(ge=1, le=10000)
    max_storage_mb: int = Field(ge=1, le=100000)
    max_connectors: int = Field(ge=0, le=50)


class TenantOut(BaseModel):
    id: UUID
    slug: str
    name: str
    status: Literal["active", "suspended", "deleting"]
    memory_enabled: bool
    quotas: Quotas


class TenantUsage(BaseModel):
    concurrent_runs: int
    runs_today: int
    tokens_today: int
    documents: int
    storage_bytes: int


class AuditOut(BaseModel):
    id: UUID
    actor_id: str | None
    action: str
    resource_type: str
    resource_id: str | None
    trace_id: str | None
    created_at: datetime
    event: dict[str, Any]


class AuditPage(Page[AuditOut]):
    pass


class ReferenceApp(BaseModel):
    id: str
    name: str
    template: str
    description: str
    threat_model: list[str]
    architecture: list[str]
    eval_suite: str
    runbook: list[str]
    status: str


class BuildInfo(BaseModel):
    version: str
    environment: str
    embedding_provider: str
    llm_provider: str
    auth_mode: str


class HealthStatus(BaseModel):
    status: Literal["ok", "degraded", "unavailable"]


class ReadyStatus(BaseModel):
    status: Literal["ok", "degraded"]
    checks: dict[str, str]

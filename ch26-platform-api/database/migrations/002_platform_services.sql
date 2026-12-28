-- 002_platform_services.sql
-- Additive migration for the running platform.
--   * knowledge_chunks at 1536 dimensions (Azure OpenAI text-embedding-3-small).
--     The 1024-dimension example in 001 is left in place but is not used.
--   * users, tenant settings, run events (SSE cursor), approvals, documents,
--     connectors, evaluation runs and tool enablement state.
-- Applied automatically on a fresh Postgres volume by docker-compose, and
-- idempotent (IF NOT EXISTS) so it can also be re-run by hand.

-- Agents: add submit-for-approval state and the template used by the runtime.
ALTER TABLE agents DROP CONSTRAINT IF EXISTS agents_status_check;
ALTER TABLE agents ADD CONSTRAINT agents_status_check
  CHECK (status IN ('draft','pending_approval','active','disabled'));
ALTER TABLE agents ADD COLUMN IF NOT EXISTS template TEXT NOT NULL DEFAULT 'knowledge'
  CHECK (template IN ('research','workflow','knowledge'));
ALTER TABLE agents ADD COLUMN IF NOT EXISTS approved_by TEXT;
ALTER TABLE agents ADD COLUMN IF NOT EXISTS approved_at TIMESTAMPTZ;

-- Runs: usage/FinOps counters, principal for memory scope, cancellation flag.
ALTER TABLE agent_runs ADD COLUMN IF NOT EXISTS agent_version INTEGER;
ALTER TABLE agent_runs ADD COLUMN IF NOT EXISTS principal_id TEXT;
ALTER TABLE agent_runs ADD COLUMN IF NOT EXISTS created_by TEXT;
ALTER TABLE agent_runs ADD COLUMN IF NOT EXISTS usage JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE agent_runs ADD COLUMN IF NOT EXISTS cancel_requested BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE agent_runs ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();

ALTER TABLE tool_invocations ADD COLUMN IF NOT EXISTS duration_ms INTEGER;
ALTER TABLE tool_invocations ADD COLUMN IF NOT EXISTS actor_id TEXT;

CREATE TABLE IF NOT EXISTS users (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id UUID NOT NULL REFERENCES tenants(id),
  username TEXT NOT NULL UNIQUE,
  display_name TEXT NOT NULL,
  password_hash TEXT NOT NULL,
  roles TEXT[] NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS tenant_settings (
  tenant_id UUID PRIMARY KEY REFERENCES tenants(id),
  memory_enabled BOOLEAN NOT NULL DEFAULT true,
  max_concurrent_runs INTEGER NOT NULL DEFAULT 4 CHECK (max_concurrent_runs >= 0),
  max_tokens_per_run INTEGER NOT NULL DEFAULT 20000 CHECK (max_tokens_per_run > 0),
  requests_per_minute INTEGER NOT NULL DEFAULT 120 CHECK (requests_per_minute > 0),
  max_storage_mb INTEGER NOT NULL DEFAULT 512 CHECK (max_storage_mb > 0),
  max_connectors INTEGER NOT NULL DEFAULT 5 CHECK (max_connectors >= 0),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Event envelope rows (see contracts/openapi and docs/architecture/api-conventions.md).
-- seq is the monotonically increasing SSE cursor.
CREATE TABLE IF NOT EXISTS run_events (
  seq BIGSERIAL PRIMARY KEY,
  event_id UUID NOT NULL DEFAULT gen_random_uuid(),
  tenant_id UUID NOT NULL REFERENCES tenants(id),
  run_id UUID NOT NULL REFERENCES agent_runs(id) ON DELETE CASCADE,
  event_type TEXT NOT NULL,
  schema_version TEXT NOT NULL DEFAULT '1.0',
  trace_id TEXT,
  data JSONB NOT NULL DEFAULT '{}'::jsonb,
  occurred_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS run_events_run_seq_idx ON run_events(run_id, seq);
CREATE INDEX IF NOT EXISTS run_events_tenant_time_idx ON run_events(tenant_id, occurred_at DESC);

CREATE TABLE IF NOT EXISTS approvals (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id UUID NOT NULL REFERENCES tenants(id),
  run_id UUID NOT NULL REFERENCES agent_runs(id) ON DELETE CASCADE,
  gate_key TEXT NOT NULL,
  tool_name TEXT NOT NULL,
  risk TEXT NOT NULL,
  arguments JSONB NOT NULL DEFAULT '{}'::jsonb,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected','expired')),
  requested_by TEXT,
  decided_by TEXT,
  decided_at TIMESTAMPTZ,
  reason TEXT,
  expires_at TIMESTAMPTZ NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (run_id, gate_key)
);
CREATE INDEX IF NOT EXISTS approvals_tenant_status_idx ON approvals(tenant_id, status, created_at DESC);

CREATE TABLE IF NOT EXISTS knowledge_documents (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id UUID NOT NULL REFERENCES tenants(id),
  collection_id UUID NOT NULL REFERENCES knowledge_collections(id) ON DELETE CASCADE,
  file_name TEXT NOT NULL,
  content_type TEXT NOT NULL,
  checksum_sha256 TEXT NOT NULL,
  size_bytes BIGINT NOT NULL CHECK (size_bytes >= 0),
  status TEXT NOT NULL DEFAULT 'uploaded'
    CHECK (status IN ('uploaded','processing','ready','failed','deleted')),
  classification TEXT NOT NULL DEFAULT 'internal'
    CHECK (classification IN ('public','internal','confidential','restricted')),
  chunk_count INTEGER NOT NULL DEFAULT 0,
  source_uri TEXT,
  error TEXT,
  steps JSONB NOT NULL DEFAULT '[]'::jsonb,
  created_by TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Idempotent upload: the same bytes in the same collection map to one live document.
CREATE UNIQUE INDEX IF NOT EXISTS knowledge_documents_checksum_live_uq
  ON knowledge_documents(tenant_id, collection_id, checksum_sha256)
  WHERE status <> 'deleted';

CREATE TABLE IF NOT EXISTS knowledge_chunks (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id UUID NOT NULL REFERENCES tenants(id),
  collection_id UUID NOT NULL REFERENCES knowledge_collections(id) ON DELETE CASCADE,
  document_id UUID NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
  chunk_index INTEGER NOT NULL,
  content TEXT NOT NULL,
  section TEXT,
  page INTEGER,
  classification TEXT NOT NULL,
  embedding_model TEXT NOT NULL,
  embedding vector(1536) NOT NULL,
  content_tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', content)) STORED,
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (document_id, chunk_index)
);
CREATE INDEX IF NOT EXISTS knowledge_chunks_scope_idx ON knowledge_chunks(tenant_id, collection_id, classification);
CREATE INDEX IF NOT EXISTS knowledge_chunks_tsv_idx ON knowledge_chunks USING GIN(content_tsv);
CREATE INDEX IF NOT EXISTS knowledge_chunks_embedding_hnsw_idx
  ON knowledge_chunks USING hnsw (embedding vector_cosine_ops);

CREATE TABLE IF NOT EXISTS connectors (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id UUID NOT NULL REFERENCES tenants(id),
  name TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('http_json')),
  status TEXT NOT NULL DEFAULT 'configured'
    CHECK (status IN ('configured','enabled','disabled','error')),
  config JSONB NOT NULL DEFAULT '{}'::jsonb,
  collection_id UUID NOT NULL REFERENCES knowledge_collections(id),
  last_health JSONB,
  last_sync JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, name)
);

CREATE TABLE IF NOT EXISTS evaluation_runs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id UUID NOT NULL REFERENCES tenants(id),
  suite TEXT NOT NULL,
  agent_id UUID REFERENCES agents(id),
  agent_version INTEGER,
  model TEXT NOT NULL,
  dataset_version TEXT NOT NULL,
  metrics JSONB NOT NULL,
  gate_passed BOOLEAN NOT NULL,
  cases JSONB NOT NULL,
  started_at TIMESTAMPTZ NOT NULL,
  completed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS evaluation_runs_tenant_idx ON evaluation_runs(tenant_id, completed_at DESC);

-- Per-tenant enablement of registry tools. Absent row = manifest default.
CREATE TABLE IF NOT EXISTS tool_states (
  tenant_id UUID NOT NULL REFERENCES tenants(id),
  tool_name TEXT NOT NULL,
  enabled BOOLEAN NOT NULL,
  updated_by TEXT,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, tool_name)
);

CREATE INDEX IF NOT EXISTS memory_records_expiry_idx ON memory_records(expires_at);
CREATE INDEX IF NOT EXISTS audit_events_action_idx ON audit_events(action);

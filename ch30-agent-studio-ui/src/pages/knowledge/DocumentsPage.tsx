import { useMemo, useRef, useState, type DragEvent, type FormEvent } from 'react';
import { api } from '../../api/client';
import type { Collection, KnowledgeDocument, Page, SearchResponse } from '../../api/types';
import { useAuth } from '../../auth/AuthContext';
import { IngestionSteps } from '../../components/IngestionSteps';
import { Card, EmptyState, ErrorBanner, NotPermitted, PageHeader, Skeleton, StatusPill, UntrustedLabel, useToast } from '../../components/ui';
import { Icon } from '../../components/icons';
import { useAsync, usePolling } from '../../hooks/useAsync';
import { formatBytes, formatCitation } from '../../lib/helpers';

const ACCEPTED = '.pdf,.docx,.txt,.md,.html,.htm';

export function DocumentsPage() {
  const { can } = useAuth();
  const toast = useToast();
  const collections = useAsync(() => api<Page<Collection>>('/v1/knowledge/collections'), []);
  const [selectedId, setSelectedId] = useState<string>('');
  const [newName, setNewName] = useState('');
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<unknown>(null);
  const [openDoc, setOpenDoc] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const activeId = selectedId || collections.data?.items[0]?.id || '';
  const collection = collections.data?.items.find((c) => c.id === activeId) ?? null;

  const docs = useAsync<Page<KnowledgeDocument>>(
    () => (activeId ? api<Page<KnowledgeDocument>>(`/v1/knowledge/collections/${activeId}/documents`) : Promise.resolve({ items: [], next_cursor: null })),
    [activeId],
  );

  const inFlight = useMemo(() => (docs.data?.items ?? []).some((d) => d.status === 'uploaded' || d.status === 'processing'), [docs.data]);
  usePolling(() => {
    if (inFlight) docs.reload();
  }, 3000);

  const createCollection = async (e: FormEvent) => {
    e.preventDefault();
    try {
      const created = await api<Collection>('/v1/knowledge/collections', { method: 'POST', body: { name: newName.trim() } });
      setNewName('');
      setSelectedId(created.id);
      toast(`Collection "${created.name}" created`, 'good');
      collections.reload();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Could not create collection', 'bad');
    }
  };

  const uploadFiles = async (files: FileList | File[]) => {
    if (!activeId) return;
    setUploading(true);
    setUploadError(null);
    try {
      for (const file of Array.from(files)) {
        const form = new FormData();
        form.append('file', file);
        await api<KnowledgeDocument>(`/v1/knowledge/collections/${activeId}/documents`, { form });
        toast(`${file.name} queued for ingestion`, 'info');
      }
      docs.reload();
      collections.reload();
    } catch (err) {
      setUploadError(err);
    } finally {
      setUploading(false);
    }
  };

  const remove = async (doc: KnowledgeDocument) => {
    if (!window.confirm(`Delete ${doc.file_name}? It is tombstoned and removed from search.`)) return;
    try {
      await api<KnowledgeDocument>(`/v1/knowledge/documents/${doc.id}`, { method: 'DELETE' });
      toast('Document deleted (tombstoned)', 'info');
      docs.reload();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Delete failed', 'bad');
    }
  };

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    if (e.dataTransfer.files.length) void uploadFiles(e.dataTransfer.files);
  };

  if (collections.forbidden) return <NotPermitted permission="knowledge:read" />;

  return (
    <>
      <PageHeader
        eyebrow="Knowledge Base"
        title="Documents & Search"
        subtitle="Upload documents into a collection. Each file moves through the ingestion pipeline, then becomes searchable with citations."
      />
      <ErrorBanner error={collections.error} onRetry={collections.reload} />

      <div className="grid grid-2">
        <Card title="Collections" delay={0}>
          {collections.loading && !collections.data ? (
            <Skeleton lines={3} />
          ) : collections.data && collections.data.items.length > 0 ? (
            <div className="chips" role="radiogroup" aria-label="Collections">
              {collections.data.items.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  role="radio"
                  aria-checked={c.id === activeId}
                  className={`filter-chip ${c.id === activeId ? 'filter-chip-active' : ''}`}
                  onClick={() => setSelectedId(c.id)}
                >
                  {c.name} · {c.document_count} docs
                </button>
              ))}
            </div>
          ) : (
            <EmptyState title="No collections" text="Create one to start uploading." icon="knowledge" />
          )}
          {collection && (
            <div className="meta" style={{ marginTop: 12 }}>
              <span>{collection.embedding_model}</span>
              <span>{collection.embedding_dimensions} dims</span>
              <span>{collection.distance_metric} distance</span>
              <span>{collection.chunk_count} chunks</span>
            </div>
          )}
          {can('knowledge:write') && (
            <form onSubmit={createCollection} className="row" style={{ marginTop: 14 }}>
              <label htmlFor="new-collection" className="sr-only">New collection name</label>
              <input id="new-collection" placeholder="New collection name" value={newName} onChange={(e) => setNewName(e.target.value)} style={{ flex: 1 }} />
              <button className="btn btn-primary" type="submit" disabled={!newName.trim()}>Create</button>
            </form>
          )}
        </Card>

        <Card title="Upload" delay={80} aside={<span className="small muted">PDF, DOCX, TXT, MD, HTML</span>}>
          {!can('knowledge:write') ? (
            <NotPermitted permission="knowledge:write" />
          ) : (
            <>
              <ErrorBanner error={uploadError} />
              <div
                className={`dropzone ${dragging ? 'drag-over' : ''}`}
                onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
                onDragLeave={() => setDragging(false)}
                onDrop={onDrop}
                role="region"
                aria-label="Drop files to upload"
              >
                <Icon name="upload" size={28} />
                <p>Drag files here, or</p>
                <label htmlFor="file-input" className="btn btn-primary" style={{ cursor: 'pointer' }}>Choose files</label>
                <input
                  id="file-input"
                  ref={inputRef}
                  type="file"
                  multiple
                  accept={ACCEPTED}
                  className="dropzone-input"
                  disabled={!activeId || uploading}
                  onChange={(e) => e.target.files && void uploadFiles(e.target.files)}
                />
                {uploading && <p className="small" role="status">Uploading...</p>}
                {!activeId && <p className="small">Select or create a collection first.</p>}
              </div>
            </>
          )}
        </Card>
      </div>

      <Card title="Ingestion pipeline and documents" delay={140}>
        {docs.forbidden ? (
          <NotPermitted permission="knowledge:read" />
        ) : docs.error !== null ? (
          <ErrorBanner error={docs.error} onRetry={docs.reload} />
        ) : docs.loading && !docs.data ? (
          <Skeleton lines={4} />
        ) : !docs.data || docs.data.items.length === 0 ? (
          <EmptyState title="No documents" text="Upload a file to watch it flow through scan, parse, chunk, embed and publish." icon="knowledge" />
        ) : (
          <ul className="list">
            {docs.data.items.map((d, i) => (
              <li key={d.id} className="enter" style={{ animationDelay: `${i * 50}ms` }}>
                <div className="row spread">
                  <button type="button" className="btn btn-ghost" aria-expanded={openDoc === d.id} onClick={() => setOpenDoc(openDoc === d.id ? null : d.id)} style={{ padding: 0 }}>
                    <strong className="wrap-text">{d.file_name}</strong>
                  </button>
                  <div className="row">
                    <StatusPill status={d.status} />
                    <span className="pill pill-muted">{d.classification}</span>
                    {can('knowledge:write') && d.status !== 'deleted' && (
                      <button type="button" className="btn btn-ghost btn-sm" onClick={() => remove(d)} aria-label={`Delete ${d.file_name}`}>
                        <Icon name="trash" size={14} /> Delete
                      </button>
                    )}
                  </div>
                </div>
                <div className="meta">
                  <span>{formatBytes(d.size_bytes)}</span>
                  <span>{d.chunk_count} chunks</span>
                  <span>{d.content_type}</span>
                  <span className="mono">sha256 {d.checksum_sha256.slice(0, 12)}…</span>
                </div>
                {d.error && <p className="small" style={{ color: 'var(--bad)' }}>{d.error}</p>}
                {openDoc === d.id && <IngestionSteps steps={d.steps} />}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <SearchPanel collectionId={activeId} canSearch={can('knowledge:read')} />
    </>
  );
}

function SearchPanel({ collectionId, canSearch }: { collectionId: string; canSearch: boolean }) {
  const [query, setQuery] = useState('');
  const [topK, setTopK] = useState(5);
  const [classification, setClassification] = useState('');
  const [result, setResult] = useState<SearchResponse | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const search = async (e: FormEvent) => {
    e.preventDefault();
    if (!collectionId) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api<SearchResponse>('/v1/knowledge/search', {
        method: 'POST',
        body: {
          collection_id: collectionId,
          query,
          top_k: topK,
          ...(classification ? { filters: { classification } } : {}),
        },
      });
      setResult(res);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title="Search" delay={200} aside={<UntrustedLabel />}>
      {!canSearch ? (
        <NotPermitted permission="knowledge:read" />
      ) : (
        <>
          <form onSubmit={search} className="form-grid" role="search" aria-label="Knowledge search">
            <div className="field span-2">
              <label htmlFor="kb-query">Query</label>
              <input id="kb-query" value={query} onChange={(e) => setQuery(e.target.value)} required maxLength={500} placeholder="e.g. refund policy for enterprise customers" />
            </div>
            <div className="field">
              <label htmlFor="kb-topk">Top results (1 to 20)</label>
              <input id="kb-topk" type="number" min={1} max={20} value={topK} onChange={(e) => setTopK(Math.min(20, Math.max(1, Number(e.target.value) || 5)))} />
            </div>
            <div className="field">
              <label htmlFor="kb-class">Classification filter</label>
              <select id="kb-class" value={classification} onChange={(e) => setClassification(e.target.value)}>
                <option value="">Any</option>
                <option value="public">public</option>
                <option value="internal">internal</option>
                <option value="confidential">confidential</option>
                <option value="restricted">restricted</option>
              </select>
            </div>
            <div className="span-2">
              <button className="btn btn-primary" type="submit" disabled={busy || !query.trim() || !collectionId}>
                <Icon name="search" size={16} /> {busy ? 'Searching...' : 'Search'}
              </button>
            </div>
          </form>
          <ErrorBanner error={error} />
          {result && (
            <div style={{ marginTop: 14 }}>
              <p className="small muted">{result.hits.length} hit(s) · retrieval {result.retrieval}</p>
              {result.hits.length === 0 && <EmptyState title="No matches" text="Try different words or another collection." />}
              {result.hits.map((h, i) => (
                <article key={h.chunk_id} className="hit" style={{ animationDelay: `${i * 70}ms` }}>
                  <div className="row spread">
                    <code>{formatCitation(h.file_name, h.page)}</code>
                    <span className="score" title="vector and lexical scores">
                      score {h.score.toFixed(3)} · vec {h.vector_score.toFixed(2)} · lex {h.lexical_score.toFixed(2)}
                    </span>
                  </div>
                  <div className="small muted">
                    {h.citation}{h.section ? ` · ${h.section}` : ''}
                  </div>
                  {/* Plain text only: React escapes document content. */}
                  <div className="hit-content">{h.content}</div>
                </article>
              ))}
            </div>
          )}
        </>
      )}
    </Card>
  );
}

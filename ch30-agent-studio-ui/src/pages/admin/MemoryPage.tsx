import { useState, type FormEvent } from 'react';
import { api } from '../../api/client';
import type { MemoryRecord, Page } from '../../api/types';
import { useAuth } from '../../auth/AuthContext';
import { Card, EmptyState, ErrorBanner, LoadMore, NotPermitted, PageHeader, Skeleton, useToast } from '../../components/ui';
import { useAsync } from '../../hooks/useAsync';
import { usePaged } from '../../hooks/usePaged';

const TYPES = ['all', 'short_term', 'episodic', 'semantic', 'procedural'] as const;

/** Downloads a JSON object as a file using a temporary object URL. */
export function downloadJson(filename: string, data: unknown): void {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export function MemoryPage() {
  const { can } = useAuth();
  const toast = useToast();
  const [principal, setPrincipal] = useState('');
  const [active, setActive] = useState('');
  const [type, setType] = useState<(typeof TYPES)[number]>('all');
  const [fact, setFact] = useState('');
  const [confidence, setConfidence] = useState(0.9);
  const [source, setSource] = useState('admin-ui');

  const settings = useAsync(() => api<{ enabled: boolean }>('/v1/memory/settings'), []);

  const records = usePaged<MemoryRecord>(
    (p): Promise<Page<MemoryRecord>> =>
      active
        ? api<Page<MemoryRecord>>('/v1/memory', { query: { ...p, principal_id: active, memory_type: type === 'all' ? undefined : type } })
        : Promise.resolve({ items: [], next_cursor: null }),
    (r) => r.id,
    [active, type],
  );

  const toggleMemory = async (enabled: boolean) => {
    try {
      const res = await api<{ enabled: boolean }>('/v1/memory/settings', { method: 'PUT', body: { enabled } });
      settings.setData(res);
      toast(`Tenant memory ${res.enabled ? 'enabled' : 'disabled'}`, 'good');
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Could not change setting', 'bad');
    }
  };

  const exportPrincipal = async () => {
    try {
      const data = await api<{ principal_id: string; records: MemoryRecord[] }>(`/v1/memory/principals/${encodeURIComponent(active)}/export`);
      downloadJson(`memory-${active}.json`, data);
      toast(`Exported ${data.records.length} record(s)`, 'good');
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Export failed', 'bad');
    }
  };

  const deletePrincipal = async () => {
    if (!window.confirm(`Delete all memory for principal ${active}? This cannot be undone.`)) return;
    try {
      const res = await api<{ deleted: number }>(`/v1/memory/principals/${encodeURIComponent(active)}`, { method: 'DELETE' });
      toast(`Deleted ${res.deleted} record(s)`, 'info');
      records.reload();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Delete failed', 'bad');
    }
  };

  const createFact = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api<MemoryRecord>('/v1/memory', {
        method: 'POST',
        body: { principal_id: principal.trim(), memory_type: 'semantic', content: { fact: fact.trim() }, provenance: { source, confidence } },
      });
      toast('Semantic memory stored', 'good');
      setFact('');
      if (principal.trim() === active) records.reload();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Could not store memory', 'bad');
    }
  };

  if (records.forbidden) return <NotPermitted permission="memory:read" />;
  const canWrite = can('memory:write');

  return (
    <>
      <PageHeader
        eyebrow="Administration"
        title="Memory"
        subtitle="Short-term, episodic, semantic and procedural memory per principal. Operators can inspect, export or erase a principal's memory."
      />

      <div className="grid grid-2">
        <Card title="Tenant memory" delay={0}>
          {settings.error !== null ? (
            <ErrorBanner error={settings.error} />
          ) : settings.loading && !settings.data ? (
            <Skeleton lines={2} />
          ) : (
            <div className="row spread">
              <div>
                <strong>{settings.data?.enabled ? 'Enabled' : 'Disabled'}</strong>
                <p className="small muted">When disabled, agents neither recall nor write memory for this tenant.</p>
              </div>
              <label className="field-inline" style={{ margin: 0 }}>
                <input
                  type="checkbox"
                  role="switch"
                  aria-label="Tenant memory enabled"
                  checked={!!settings.data?.enabled}
                  disabled={!canWrite}
                  onChange={(e) => toggleMemory(e.target.checked)}
                />
                <span>{canWrite ? 'Toggle' : 'read only'}</span>
              </label>
            </div>
          )}
        </Card>

        <Card title="Store a semantic fact" delay={60}>
          {!canWrite ? (
            <p className="muted small">Requires memory:write.</p>
          ) : (
            <form onSubmit={createFact} noValidate>
              <div className="field">
                <label htmlFor="mem-principal-new">Principal id</label>
                <input id="mem-principal-new" value={principal} onChange={(e) => setPrincipal(e.target.value)} required />
              </div>
              <div className="field">
                <label htmlFor="mem-fact">Fact</label>
                <textarea id="mem-fact" value={fact} onChange={(e) => setFact(e.target.value)} required maxLength={1000} />
              </div>
              <div className="form-grid">
                <div className="field">
                  <label htmlFor="mem-source">Source</label>
                  <input id="mem-source" value={source} onChange={(e) => setSource(e.target.value)} />
                </div>
                <div className="field">
                  <label htmlFor="mem-confidence">Confidence (0 to 1)</label>
                  <input id="mem-confidence" type="number" min={0} max={1} step={0.05} value={confidence} onChange={(e) => setConfidence(Number(e.target.value))} />
                </div>
              </div>
              <button className="btn btn-primary" type="submit" disabled={!principal.trim() || !fact.trim()}>Store fact</button>
            </form>
          )}
        </Card>
      </div>

      <Card title="Principal memory" delay={120}>
        <div className="form-grid" style={{ marginBottom: 12 }}>
          <div className="field">
            <label htmlFor="mem-principal">Principal id</label>
            <input id="mem-principal" value={principal} onChange={(e) => setPrincipal(e.target.value)} placeholder="user or service id" />
          </div>
          <div className="field">
            <label htmlFor="mem-type">Memory type</label>
            <select id="mem-type" value={type} onChange={(e) => setType(e.target.value as (typeof TYPES)[number])}>
              {TYPES.map((t) => <option key={t} value={t}>{t.replace('_', ' ')}</option>)}
            </select>
          </div>
        </div>
        <div className="row" style={{ marginBottom: 12 }}>
          <button className="btn" onClick={() => setActive(principal.trim())} disabled={!principal.trim()}>Load principal</button>
          <button className="btn" onClick={exportPrincipal} disabled={!active}>Export JSON</button>
          {canWrite && <button className="btn btn-bad" onClick={deletePrincipal} disabled={!active}>Delete principal memory</button>}
        </div>
        {!active ? (
          <EmptyState title="Choose a principal" text="Enter an id and load its memory records." icon="admin" />
        ) : records.error !== null ? (
          <ErrorBanner error={records.error} onRetry={records.reload} />
        ) : records.loading ? (
          <Skeleton lines={4} />
        ) : records.items.length === 0 ? (
          <EmptyState title="No memory records" text="This principal has nothing stored for the selected type." icon="admin" />
        ) : (
          <>
            <ul className="list">
              {records.items.map((r) => (
                <li key={r.id}>
                  <div className="row spread">
                    <span className="pill pill-info">{r.memory_type.replace('_', ' ')}</span>
                    <span className="small muted">{new Date(r.created_at).toLocaleString()}{r.expires_at ? ` · expires ${new Date(r.expires_at).toLocaleString()}` : ''}</span>
                  </div>
                  <pre className="code-block" style={{ marginTop: 6 }}>{JSON.stringify(r.content, null, 2)}</pre>
                  <p className="small muted">provenance: {JSON.stringify(r.provenance)}</p>
                </li>
              ))}
            </ul>
            <LoadMore onClick={records.loadMore} loading={records.loadingMore} visible={records.hasMore} />
          </>
        )}
      </Card>
    </>
  );
}

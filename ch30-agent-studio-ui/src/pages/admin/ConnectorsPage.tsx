import { useState, type FormEvent } from 'react';
import { api } from '../../api/client';
import type { Collection, Connector, Page } from '../../api/types';
import { Card, EmptyState, ErrorBanner, LoadMore, NotPermitted, PageHeader, Skeleton, StatusPill, useToast } from '../../components/ui';
import { useAsync } from '../../hooks/useAsync';
import { usePaged } from '../../hooks/usePaged';

export function ConnectorsPage() {
  const toast = useToast();
  const [busy, setBusy] = useState<string | null>(null);
  const [form, setForm] = useState({ name: '', base_url: '', path: '/items', hosts: '', collection_id: '' });
  const connectors = usePaged<Connector>((p) => api<Page<Connector>>('/v1/connectors', { query: p }), (c) => c.id, []);
  const collections = useAsync(() => api<Page<Collection>>('/v1/knowledge/collections'), []);

  const act = async (c: Connector, action: 'test' | 'enable' | 'disable' | 'sync') => {
    setBusy(c.id);
    try {
      const res = await api<Connector | { connector: Connector; items_ingested: number; cursor: string | null }>(
        `/v1/connectors/${c.id}/${action}`,
        { method: 'POST' },
      );
      if (action === 'sync' && 'items_ingested' in res) {
        toast(`${c.name}: ingested ${res.items_ingested} item(s)`, 'good');
      } else {
        toast(`${c.name}: ${action} done`, 'good');
      }
      connectors.reload();
    } catch (err) {
      toast(err instanceof Error ? err.message : `${action} failed`, 'bad');
    } finally {
      setBusy(null);
    }
  };

  const create = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api<Connector>('/v1/connectors', {
        method: 'POST',
        body: {
          name: form.name.trim(),
          kind: 'http_json',
          config: {
            base_url: form.base_url.trim(),
            path: form.path.trim(),
            allowlisted_hosts: form.hosts.split(',').map((h) => h.trim()).filter(Boolean),
          },
          collection_id: form.collection_id,
        },
      });
      toast('Connector created', 'good');
      setForm({ ...form, name: '' });
      connectors.reload();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Create failed', 'bad');
    }
  };

  if (connectors.forbidden) return <NotPermitted permission="connectors:manage" />;

  return (
    <>
      <PageHeader
        eyebrow="Administration"
        title="Connectors"
        subtitle="HTTP JSON connectors that sync enterprise records into a knowledge collection. Hosts must be on the allowlist; secrets are never shown."
      />
      <div className="grid grid-2">
        <Card title="Connectors" delay={0}>
          <ErrorBanner error={connectors.error} onRetry={connectors.reload} />
          {connectors.loading && connectors.items.length === 0 ? (
            <Skeleton lines={4} />
          ) : connectors.items.length === 0 ? (
            <EmptyState title="No connectors" text="Create one on the right." icon="admin" />
          ) : (
            <ul className="list">
              {connectors.items.map((c) => (
                <li key={c.id} className="enter">
                  <div className="row spread">
                    <strong>{c.name}</strong>
                    <StatusPill status={c.status} />
                  </div>
                  <div className="meta">
                    <span>{c.kind}</span>
                    <span>{String(c.config.base_url ?? '')}{String(c.config.path ?? '')}</span>
                  </div>
                  <p className="small muted">
                    health: {c.last_health ? `${c.last_health.ok ? 'ok' : 'failing'} · ${c.last_health.message}` : 'not tested'}
                    {' · '}last sync: {c.last_sync ? `${new Date(c.last_sync.at).toLocaleString()} (${c.last_sync.items_ingested} items)` : 'never'}
                  </p>
                  <div className="row">
                    <button className="btn btn-sm" disabled={busy === c.id} onClick={() => act(c, 'test')}>Test</button>
                    <button className="btn btn-sm btn-good" disabled={busy === c.id} onClick={() => act(c, 'enable')}>Enable</button>
                    <button className="btn btn-sm" disabled={busy === c.id} onClick={() => act(c, 'disable')}>Disable</button>
                    <button className="btn btn-sm btn-primary" disabled={busy === c.id || c.status !== 'enabled'} onClick={() => act(c, 'sync')}>Sync now</button>
                  </div>
                </li>
              ))}
            </ul>
          )}
          <LoadMore onClick={connectors.loadMore} loading={connectors.loadingMore} visible={connectors.hasMore} />
        </Card>

        <Card title="New HTTP JSON connector" delay={80}>
          <form onSubmit={create} noValidate>
            <div className="field">
              <label htmlFor="c-name">Name</label>
              <input id="c-name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
            </div>
            <div className="field">
              <label htmlFor="c-base">Base URL</label>
              <input id="c-base" type="url" placeholder="https://records.example.com" value={form.base_url} onChange={(e) => setForm({ ...form, base_url: e.target.value })} required />
            </div>
            <div className="form-grid">
              <div className="field">
                <label htmlFor="c-path">Path</label>
                <input id="c-path" value={form.path} onChange={(e) => setForm({ ...form, path: e.target.value })} />
              </div>
              <div className="field">
                <label htmlFor="c-coll">Target collection</label>
                <select id="c-coll" value={form.collection_id} onChange={(e) => setForm({ ...form, collection_id: e.target.value })} required>
                  <option value="">Select...</option>
                  {collections.data?.items.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                </select>
              </div>
            </div>
            <div className="field">
              <label htmlFor="c-hosts">Allowlisted hosts (comma separated)</label>
              <input id="c-hosts" value={form.hosts} onChange={(e) => setForm({ ...form, hosts: e.target.value })} placeholder="records.example.com" />
              <p className="hint">Requests to any other host are refused.</p>
            </div>
            <button className="btn btn-primary" type="submit" disabled={!form.name.trim() || !form.base_url.trim() || !form.collection_id}>Create connector</button>
          </form>
        </Card>
      </div>
    </>
  );
}

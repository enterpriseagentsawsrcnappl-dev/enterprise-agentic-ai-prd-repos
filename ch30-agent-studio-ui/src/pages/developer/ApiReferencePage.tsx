import { useMemo, useState } from 'react';
import { api, buildUrl, getToken } from '../../api/client';
import type { OpenApiDocument } from '../../api/types';
import { Card, EmptyState, ErrorBanner, PageHeader, Skeleton } from '../../components/ui';
import { Icon } from '../../components/icons';
import { useAsync } from '../../hooks/useAsync';
import { filterOperations, flattenOperations, groupByTag, isSimpleGet, requestSchemaName, type FlatOperation } from '../../lib/openapi';

export function ApiReferencePage() {
  const doc = useAsync(() => api<OpenApiDocument>('/openapi.json', { auth: false }), []);
  const [query, setQuery] = useState('');

  const groups = useMemo(() => {
    if (!doc.data) return [];
    const flat = flattenOperations(doc.data);
    return groupByTag(filterOperations(flat, query), (doc.data.tags ?? []).map((t) => t.name));
  }, [doc.data, query]);

  const total = doc.data ? flattenOperations(doc.data).length : 0;

  return (
    <>
      <PageHeader
        eyebrow="Developer"
        title="API Reference"
        subtitle="Every route from /openapi.json, grouped by tag. Use Swagger UI for interactive docs, or the raw document for codegen."
        actions={
          <>
            <a className="btn btn-primary" href="/docs" target="_blank" rel="noreferrer">
              <Icon name="external" size={16} /> Open Swagger UI
            </a>
            <a className="btn" href="/openapi.json" target="_blank" rel="noreferrer">
              <Icon name="api" size={16} /> Raw openapi.json
            </a>
          </>
        }
      />

      <Card delay={0}>
        {doc.loading && !doc.data ? (
          <Skeleton lines={3} />
        ) : doc.error !== null ? (
          <ErrorBanner error={doc.error} onRetry={doc.reload} />
        ) : doc.data ? (
          <div className="row spread">
            <div>
              <h2>{doc.data.info.title}</h2>
              <p className="small muted">version {doc.data.info.version} · OpenAPI {doc.data.openapi} · {total} operations</p>
            </div>
            <div className="search-box" style={{ minWidth: 260, flex: 1, maxWidth: 420 }}>
              <label htmlFor="api-search" className="sr-only">Filter operations</label>
              <input id="api-search" type="search" placeholder="Filter by path, method, summary or tag" value={query} onChange={(e) => setQuery(e.target.value)} />
            </div>
          </div>
        ) : null}
      </Card>

      {doc.data && groups.length === 0 && <EmptyState title="No operations match" text="Clear the filter to see every route." icon="api" />}

      {groups.map(([tag, items], gi) => (
        <section key={tag} aria-label={`${tag} operations`} style={{ marginBottom: 8 }}>
          <h2 className="letter-head" style={{ position: 'static' }}>{tag} <span className="small muted">({items.length})</span></h2>
          {items.map((item, i) => (
            <OperationCard key={`${item.method}-${item.path}`} item={item} delay={Math.min(gi * 40 + i * 25, 600)} />
          ))}
        </section>
      ))}
    </>
  );
}

function OperationCard({ item, delay }: { item: FlatOperation; delay: number }) {
  const [open, setOpen] = useState(false);
  const [tryResult, setTryResult] = useState<string | null>(null);
  const [tryBusy, setTryBusy] = useState(false);
  const { op } = item;
  const body = requestSchemaName(op);

  const tryIt = async () => {
    setTryBusy(true);
    try {
      const token = getToken();
      const res = await fetch(buildUrl(item.path), { headers: token ? { Authorization: `Bearer ${token}`, Accept: 'application/json' } : { Accept: 'application/json' } });
      const text = await res.text();
      setTryResult(`HTTP ${res.status} · trace ${res.headers.get('X-Trace-Id') ?? 'n/a'}\n${text.slice(0, 2000)}`);
    } catch (err) {
      setTryResult(err instanceof Error ? err.message : 'Request failed');
    } finally {
      setTryBusy(false);
    }
  };

  return (
    <article className="card enter" style={{ animationDelay: `${delay}ms`, padding: 14 }}>
      <button type="button" className="row spread" aria-expanded={open} onClick={() => setOpen(!open)} style={{ width: '100%', background: 'none', border: 'none', color: 'var(--text)', padding: 0, cursor: 'pointer', font: 'inherit' }}>
        <span className="row">
          <span className={`method method-${item.method.toLowerCase()}`}>{item.method}</span>
          <code>{item.path}</code>
        </span>
        <span className="small muted">{op.summary ?? ''}</span>
      </button>
      {open && (
        <div className="stack" style={{ marginTop: 12 }}>
          {op.description && <p className="small">{op.description}</p>}
          {op.parameters && op.parameters.length > 0 && (
            <div className="table-wrap">
              <table>
                <thead><tr><th scope="col">Parameter</th><th scope="col">In</th><th scope="col">Required</th><th scope="col">Description</th></tr></thead>
                <tbody>
                  {op.parameters.map((p) => (
                    <tr key={`${p.in}-${p.name}`}><td><code>{p.name}</code></td><td>{p.in}</td><td>{p.required ? 'yes' : 'no'}</td><td className="small">{p.description ?? ''}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {body && <p className="small">Request body: <code>{body}</code></p>}
          <p className="small">Responses: {Object.keys(op.responses ?? {}).map((code) => <span key={code} className="pill pill-neutral" style={{ marginRight: 6 }}>{code}</span>)}</p>
          {isSimpleGet(item) && (
            <div>
              <button type="button" className="btn btn-sm" onClick={tryIt} disabled={tryBusy}>{tryBusy ? 'Sending...' : 'Try it (GET with your token)'}</button>
              {tryResult && <pre className="code-block" style={{ marginTop: 8 }}>{tryResult}</pre>}
            </div>
          )}
        </div>
      )}
    </article>
  );
}

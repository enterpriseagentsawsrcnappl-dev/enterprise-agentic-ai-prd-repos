import { useState } from 'react';
import { api, apiBlob } from '../../api/client';
import type { AuditEvent, Page } from '../../api/types';
import { Card, EmptyState, ErrorBanner, LoadMore, NotPermitted, PageHeader, Skeleton, useToast } from '../../components/ui';
import { Icon } from '../../components/icons';
import { usePaged } from '../../hooks/usePaged';

export function AuditPage() {
  const toast = useToast();
  const [exporting, setExporting] = useState(false);
  const audit = usePaged<AuditEvent>((p) => api<Page<AuditEvent>>('/v1/governance/audit', { query: p }), (e) => e.id, []);

  // The export needs the bearer token, so a plain link would not work. Fetch the CSV and save it.
  const exportCsv = async () => {
    setExporting(true);
    try {
      const blob = await apiBlob('/v1/governance/audit/export');
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `audit-${new Date().toISOString().slice(0, 10)}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Export failed', 'bad');
    } finally {
      setExporting(false);
    }
  };

  if (audit.forbidden) return <NotPermitted permission="governance:read" />;

  return (
    <>
      <PageHeader
        eyebrow="Administration"
        title="Governance & Audit"
        subtitle="Append-only record of who changed what. Each row carries the trace id for correlation with runs and logs."
        actions={
          <button className="btn btn-primary" onClick={exportCsv} disabled={exporting}>
            <Icon name="download" size={16} /> {exporting ? 'Exporting...' : 'Export CSV'}
          </button>
        }
      />
      <Card delay={0}>
        {audit.error !== null ? (
          <ErrorBanner error={audit.error} onRetry={audit.reload} />
        ) : audit.loading ? (
          <Skeleton lines={6} />
        ) : audit.items.length === 0 ? (
          <EmptyState title="No audit events" icon="shield" />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">When</th>
                  <th scope="col">Actor</th>
                  <th scope="col">Action</th>
                  <th scope="col">Resource</th>
                  <th scope="col">Trace</th>
                </tr>
              </thead>
              <tbody>
                {audit.items.map((e) => (
                  <tr key={e.id}>
                    <td className="small">{new Date(e.created_at).toLocaleString()}</td>
                    <td>{e.actor_id}</td>
                    <td><code>{e.action}</code></td>
                    <td className="small">{e.resource_type} <code>{e.resource_id}</code></td>
                    <td className="small"><code>{e.trace_id}</code></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <LoadMore onClick={audit.loadMore} loading={audit.loadingMore} visible={audit.hasMore} />
      </Card>
    </>
  );
}

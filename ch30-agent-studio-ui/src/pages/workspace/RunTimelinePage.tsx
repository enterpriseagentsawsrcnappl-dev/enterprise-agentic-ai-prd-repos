import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../api/client';
import type { Page, Run, RunStatus } from '../../api/types';
import { EmptyState, ErrorBanner, LoadMore, NotPermitted, PageHeader, Skeleton, StatusPill } from '../../components/ui';
import { usePaged } from '../../hooks/usePaged';
import { formatMs, formatUsd } from '../../lib/helpers';

const STATUSES: ('all' | RunStatus)[] = ['all', 'queued', 'running', 'waiting_approval', 'succeeded', 'failed', 'cancelled'];

export function RunTimelinePage() {
  const [status, setStatus] = useState<'all' | RunStatus>('all');
  const runs = usePaged<Run>(
    (p) =>
      api<Page<Run>>('/v1/runs', {
        query: { ...p, status: status === 'all' ? undefined : status },
      }),
    (r) => r.id,
    [status],
  );

  return (
    <>
      <PageHeader
        eyebrow="Workspace"
        title="Run Timeline"
        subtitle="Every agent run with its status, latency and cost. Open a run to replay its events and trace waterfall."
        actions={
          <label className="row" style={{ margin: 0 }}>
            <span>Status</span>
            <select value={status} onChange={(e) => setStatus(e.target.value as 'all' | RunStatus)} style={{ width: 'auto' }}>
              {STATUSES.map((s) => (
                <option key={s} value={s}>{s === 'all' ? 'All statuses' : s.replace('_', ' ')}</option>
              ))}
            </select>
          </label>
        }
      />
      {runs.forbidden ? (
        <NotPermitted permission="runs:read" />
      ) : runs.error !== null ? (
        <ErrorBanner error={runs.error} onRetry={runs.reload} />
      ) : runs.loading ? (
        <Skeleton lines={6} />
      ) : runs.items.length === 0 ? (
        <EmptyState title="No runs match" text="Try another status, or start a run in the playground." icon="runs" />
      ) : (
        <div className="card enter">
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Run</th>
                  <th scope="col">Agent</th>
                  <th scope="col">Status</th>
                  <th scope="col">Started</th>
                  <th scope="col">Latency</th>
                  <th scope="col">Cost</th>
                  <th scope="col">Tools</th>
                </tr>
              </thead>
              <tbody>
                {runs.items.map((r) => (
                  <tr key={r.id}>
                    <td><Link to={`/runs/${r.id}`}><code>{r.id.slice(0, 8)}</code></Link></td>
                    <td>{r.agent_name}</td>
                    <td><StatusPill status={r.status} /></td>
                    <td className="small">{new Date(r.created_at).toLocaleString()}</td>
                    <td>{formatMs(r.usage.latency_ms)}</td>
                    <td>{formatUsd(r.usage.estimated_cost_usd)}</td>
                    <td>{r.usage.tool_calls}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <LoadMore onClick={runs.loadMore} loading={runs.loadingMore} visible={runs.hasMore} />
        </div>
      )}
    </>
  );
}

import { useState } from 'react';
import { api } from '../../api/client';
import type { Page, Tool, ToolInvocation } from '../../api/types';
import { useAuth } from '../../auth/AuthContext';
import { Card, EmptyState, ErrorBanner, LoadMore, NotPermitted, PageHeader, Skeleton, StatusPill, useToast } from '../../components/ui';
import { useAsync } from '../../hooks/useAsync';
import { usePaged } from '../../hooks/usePaged';
import { formatMs } from '../../lib/helpers';

export function McpToolsPage() {
  const { can } = useAuth();
  const toast = useToast();
  const [busy, setBusy] = useState<string | null>(null);
  const tools = usePaged<Tool>((p) => api<Page<Tool>>('/v1/tools', { query: p }), (t) => t.name, []);
  const invocations = useAsync(() => api<Page<ToolInvocation>>('/v1/tools/invocations', { query: { limit: 10 } }), []);

  const toggle = async (tool: Tool) => {
    setBusy(tool.name);
    try {
      await api<Tool>(`/v1/tools/${encodeURIComponent(tool.name)}/${tool.enabled ? 'disable' : 'enable'}`, { method: 'POST' });
      toast(`${tool.name} ${tool.enabled ? 'disabled' : 'enabled'}`, 'good');
      tools.reload();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Change failed', 'bad');
    } finally {
      setBusy(null);
    }
  };

  return (
    <>
      <PageHeader
        eyebrow="Administration"
        title="MCP Tools"
        subtitle="The tool registry. A tool must be enabled, pass schema and policy checks, and clear approval if its risk requires it."
      />
      {tools.forbidden ? (
        <NotPermitted permission="tools:read" />
      ) : tools.error !== null ? (
        <ErrorBanner error={tools.error} onRetry={tools.reload} />
      ) : tools.loading ? (
        <Skeleton lines={6} />
      ) : tools.items.length === 0 ? (
        <EmptyState title="No tools registered" icon="admin" />
      ) : (
        <Card title="Registry" delay={0}>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Tool</th>
                  <th scope="col">Server</th>
                  <th scope="col">Transport</th>
                  <th scope="col">Risk</th>
                  <th scope="col">Trust</th>
                  <th scope="col">Timeout</th>
                  <th scope="col">Status</th>
                  <th scope="col"><span className="sr-only">Action</span></th>
                </tr>
              </thead>
              <tbody>
                {tools.items.map((t) => (
                  <tr key={t.name}>
                    <td>
                      <code>{t.name}</code> <span className="small muted">v{t.version}</span>
                      <div className="small muted">{t.description}</div>
                    </td>
                    <td>{t.server}</td>
                    <td>{t.transport}</td>
                    <td><StatusPill status={t.risk} /></td>
                    <td className="small">{t.trust_level}</td>
                    <td>{formatMs(t.timeout_ms)}</td>
                    <td>{t.enabled ? <StatusPill status="enabled" /> : <StatusPill status="disabled" />}</td>
                    <td>
                      {can('tools:manage') && (
                        <button className={`btn btn-sm ${t.enabled ? 'btn-bad' : 'btn-good'}`} disabled={busy === t.name} onClick={() => toggle(t)}>
                          {t.enabled ? 'Disable' : 'Enable'}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <LoadMore onClick={tools.loadMore} loading={tools.loadingMore} visible={tools.hasMore} />
        </Card>
      )}

      <Card title="Recent invocations" delay={120}>
        {invocations.forbidden ? (
          <NotPermitted permission="tools:read" />
        ) : invocations.error !== null ? (
          <ErrorBanner error={invocations.error} />
        ) : invocations.loading && !invocations.data ? (
          <Skeleton lines={3} />
        ) : !invocations.data || invocations.data.items.length === 0 ? (
          <p className="muted">No invocations recorded yet.</p>
        ) : (
          <ul className="list">
            {invocations.data.items.map((inv) => (
              <li key={inv.id} className="row spread">
                <span><code>{inv.tool_name}</code> <span className="small muted">v{inv.tool_version}</span></span>
                <span className="row">
                  <StatusPill status={inv.status === 'succeeded' ? 'ok' : inv.status === 'denied' ? 'deny' : inv.status === 'approval_required' ? 'pending' : 'error'} label={inv.status.replace('_', ' ')} />
                  <span className="small muted">{formatMs(inv.duration_ms)}</span>
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </>
  );
}

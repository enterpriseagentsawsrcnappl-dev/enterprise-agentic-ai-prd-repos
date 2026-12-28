import { Link } from 'react-router-dom';
import { api } from '../../api/client';
import type { ObservabilitySummary, Page, Run } from '../../api/types';
import { useAuth } from '../../auth/AuthContext';
import { ArchitectureFlow } from '../../components/ArchitectureFlow';
import { Card, CountUp, EmptyState, ErrorBanner, NotPermitted, PageHeader, Skeleton, Sparkline, StatusPill } from '../../components/ui';
import { useAsync } from '../../hooks/useAsync';
import { formatMs, formatUsd } from '../../lib/helpers';

interface Kpi {
  label: string;
  value: number;
  format?: (n: number) => string;
  hint: string;
}

export function DashboardPage() {
  const { user, can } = useAuth();
  const summary = useAsync(() => api<ObservabilitySummary>('/v1/observability/summary', { query: { window: '24h' } }), []);
  const recent = useAsync(() => api<Page<Run>>('/v1/runs', { query: { limit: 6 } }), []);

  const s = summary.data;
  const kpis: Kpi[] = s
    ? [
        { label: 'Runs (24h)', value: s.runs_total, hint: `${s.runs_by_status.succeeded ?? 0} succeeded` },
        { label: 'Success rate', value: s.success_rate * 100, format: (n) => `${n.toFixed(1)}%`, hint: 'succeeded / total' },
        { label: 'p95 latency', value: s.latency_ms_p95, format: (n) => formatMs(n), hint: `p50 ${formatMs(s.latency_ms_p50)}` },
        { label: 'Est. cost', value: s.estimated_cost_usd, format: (n) => formatUsd(n), hint: `${s.prompt_tokens + s.completion_tokens} tokens` },
        { label: 'Pending approvals', value: s.pending_approvals, hint: 'waiting for a decision' },
        { label: 'Policy denials', value: s.policy_denials, hint: `${s.tool_calls} tool calls` },
      ]
    : [];

  return (
    <>
      <PageHeader
        eyebrow={user?.tenant_slug ? `Tenant ${user.tenant_slug}` : 'Workspace'}
        title={`Welcome, ${user?.display_name ?? 'operator'}`}
        subtitle="Live view of agent activity over the last 24 hours, the request path through the platform, and the latest runs."
        actions={
          <>
            {can('runs:create') && <Link className="btn btn-primary" to="/playground">Open playground</Link>}
            {can('agents:read') && <Link className="btn" to="/agents">Agent catalogue</Link>}
          </>
        }
      />

      {!can('observability:read') ? (
        <Card title="Activity" delay={0}><NotPermitted permission="observability:read" /></Card>
      ) : summary.error !== null ? (
        <ErrorBanner error={summary.error} onRetry={summary.reload} />
      ) : (
        <div className="grid grid-3" style={{ marginBottom: 16 }}>
          {summary.loading && !s
            ? Array.from({ length: 6 }, (_, i) => <Card key={i} delay={i * 60}><Skeleton lines={2} /></Card>)
            : kpis.map((k, i) => (
                <Card key={k.label} className="kpi" delay={i * 70}>
                  <div className="kpi-label">{k.label}</div>
                  <div className="kpi-value">
                    <CountUp value={k.value} format={k.format} />
                  </div>
                  <div className="kpi-hint">{k.hint}</div>
                </Card>
              ))}
        </div>
      )}

      <div className="grid grid-2">
        <Card title="Run activity (hourly)" delay={120}>
          {s ? (
            <>
              <Sparkline
                label="Runs per hour"
                values={s.timeseries.map((p) => p.runs)}
              />
              <p className="small muted">
                {s.timeseries.reduce((acc, p) => acc + p.failures, 0)} failures across {s.timeseries.length} hourly buckets.
              </p>
            </>
          ) : summary.loading ? (
            <Skeleton lines={3} />
          ) : (
            <EmptyState title="No activity data" text="Runs will appear here once agents start working." />
          )}
        </Card>

        <Card title="Recent runs" delay={180} aside={can('runs:read') ? <Link to="/runs">View all</Link> : undefined}>
          {!can('runs:read') ? (
            <NotPermitted permission="runs:read" />
          ) : recent.error !== null ? (
            <ErrorBanner error={recent.error} onRetry={recent.reload} />
          ) : recent.loading ? (
            <Skeleton lines={4} />
          ) : recent.data && recent.data.items.length > 0 ? (
            <ul className="list">
              {recent.data.items.map((r) => (
                <li key={r.id}>
                  <Link to={`/runs/${r.id}`} className="run-link">
                    <span>
                      <strong>{r.agent_name}</strong>
                      <span className="small muted"> · {new Date(r.created_at).toLocaleString()}</span>
                    </span>
                    <StatusPill status={r.status} />
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState title="No runs yet" text="Start one from the playground." />
          )}
        </Card>
      </div>

      <Card title="How a request flows through the platform" delay={240}>
        <ArchitectureFlow />
      </Card>
    </>
  );
}

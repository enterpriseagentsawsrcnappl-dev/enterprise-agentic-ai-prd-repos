import { useState, type FormEvent } from 'react';
import { api } from '../../api/client';
import type { ObservabilitySummary, RunTrace } from '../../api/types';
import { TraceWaterfall } from '../../components/RunTimeline';
import { BarRow, Card, CountUp, EmptyState, ErrorBanner, NotPermitted, PageHeader, Skeleton, Sparkline, useToast } from '../../components/ui';
import { useAsync } from '../../hooks/useAsync';
import { formatMs, formatUsd } from '../../lib/helpers';

const WINDOWS = ['1h', '24h', '7d'];

export function ObservabilityPage() {
  const toast = useToast();
  const [timeWindow, setTimeWindow] = useState('24h');
  const summary = useAsync(() => api<ObservabilitySummary>('/v1/observability/summary', { query: { window: timeWindow } }), [timeWindow]);
  const [runId, setRunId] = useState('');
  const [trace, setTrace] = useState<RunTrace | null>(null);
  const [traceError, setTraceError] = useState<unknown>(null);

  const loadTrace = async (e: FormEvent) => {
    e.preventDefault();
    setTraceError(null);
    try {
      setTrace(await api<RunTrace>(`/v1/observability/runs/${encodeURIComponent(runId.trim())}/trace`));
    } catch (err) {
      setTrace(null);
      setTraceError(err);
      toast('Trace not found or not permitted', 'bad');
    }
  };

  if (summary.forbidden) return <NotPermitted permission="observability:read" />;
  const s = summary.data;

  return (
    <>
      <PageHeader
        eyebrow="Administration"
        title="Observability"
        subtitle="Health of agent runs: volume, success, latency, tokens and cost, with per-run OpenTelemetry trace waterfalls."
        actions={
          <label className="row" style={{ margin: 0 }}>
            <span>Window</span>
            <select value={timeWindow} onChange={(e) => setTimeWindow(e.target.value)} style={{ width: 'auto' }}>
              {WINDOWS.map((w) => <option key={w} value={w}>{w}</option>)}
            </select>
          </label>
        }
      />
      <ErrorBanner error={summary.error} onRetry={summary.reload} />
      {!s && summary.loading ? (
        <Skeleton lines={6} />
      ) : s ? (
        <>
          <div className="grid grid-4" style={{ marginBottom: 16 }}>
            <Card className="kpi" delay={0}><div className="kpi-label">Runs</div><div className="kpi-value"><CountUp value={s.runs_total} /></div><div className="kpi-hint">{s.runs_by_status.failed ?? 0} failed</div></Card>
            <Card className="kpi" delay={60}><div className="kpi-label">Success rate</div><div className="kpi-value"><CountUp value={s.success_rate * 100} format={(n) => `${n.toFixed(1)}%`} /></div></Card>
            <Card className="kpi" delay={120}><div className="kpi-label">Latency p95</div><div className="kpi-value"><CountUp value={s.latency_ms_p95} format={(n) => formatMs(n)} /></div><div className="kpi-hint">p50 {formatMs(s.latency_ms_p50)}</div></Card>
            <Card className="kpi" delay={180}><div className="kpi-label">Cost</div><div className="kpi-value"><CountUp value={s.estimated_cost_usd} format={(n) => formatUsd(n)} /></div><div className="kpi-hint">{s.policy_denials} policy denials</div></Card>
          </div>

          <div className="grid grid-2">
            <Card title="By agent" delay={200}>
              {s.by_agent.length === 0 ? <EmptyState title="No agent runs" /> : (
                <>
                  {s.by_agent.map((a) => (
                    <BarRow key={a.agent_id} label={`${a.agent_name} · ${a.runs} runs`} value={a.runs} max={Math.max(...s.by_agent.map((x) => x.runs), 1)} display={`p95 ${formatMs(a.latency_ms_p95)}`} />
                  ))}
                </>
              )}
            </Card>
            <Card title="By model" delay={260}>
              {s.by_model.length === 0 ? <EmptyState title="No model calls" /> : (
                <>
                  {s.by_model.map((m) => (
                    <BarRow key={m.model} label={`${m.model} · ${m.calls} calls`} value={m.tokens} max={Math.max(...s.by_model.map((x) => x.tokens), 1)} display={`${m.tokens.toLocaleString()} tokens · ${formatUsd(m.estimated_cost_usd)}`} tone="good" />
                  ))}
                </>
              )}
            </Card>
          </div>

          <Card title="Runs per hour" delay={320} aside={<span className="small muted">{s.timeseries.reduce((n, p) => n + p.failures, 0)} failures</span>}>
            <Sparkline label="Runs per hour" values={s.timeseries.map((p) => p.runs)} height={90} />
          </Card>
        </>
      ) : null}

      <Card title="Run trace waterfall" delay={380}>
        <form onSubmit={loadTrace} className="row" role="search" aria-label="Find a run trace">
          <div className="field" style={{ flex: 1, minWidth: 240, margin: 0 }}>
            <label htmlFor="trace-run">Run id</label>
            <input id="trace-run" value={runId} onChange={(e) => setRunId(e.target.value)} required />
          </div>
          <button className="btn btn-primary" type="submit" disabled={!runId.trim()} style={{ alignSelf: 'flex-end' }}>Load trace</button>
        </form>
        <div style={{ marginTop: 12 }}>
          <ErrorBanner error={traceError} />
          {trace && (
            <>
              <p className="small muted">trace {trace.trace_id} · {trace.spans.length} spans</p>
              <TraceWaterfall spans={trace.spans} />
            </>
          )}
        </div>
      </Card>
    </>
  );
}

import { Link, useParams } from 'react-router-dom';
import { api, isForbidden } from '../../api/client';
import type { Page, Run, RunAnswer, RunEvent, RunTrace } from '../../api/types';
import { useAuth } from '../../auth/AuthContext';
import { RunEventTimeline, TraceWaterfall } from '../../components/RunTimeline';
import { Card, EmptyState, ErrorBanner, NotPermitted, PageHeader, Skeleton, StatusPill, UntrustedLabel, useToast } from '../../components/ui';
import { useAsync } from '../../hooks/useAsync';
import { formatCitation, formatMs, formatUsd } from '../../lib/helpers';

/** Reads every page of events. The cursor is the last sequence number as a string. */
export async function fetchAllEvents(runId: string): Promise<RunEvent[]> {
  const all: RunEvent[] = [];
  let after: string | null = null;
  for (let guard = 0; guard < 500; guard++) {
    const page: Page<RunEvent> = await api<Page<RunEvent>>(`/v1/runs/${runId}/events`, {
      query: { after: after ?? undefined, limit: 200 },
    });
    all.push(...page.items);
    if (!page.next_cursor || page.items.length === 0) break;
    after = page.next_cursor;
  }
  return all;
}

interface DetailData {
  run: Run;
  events: RunEvent[];
  trace: RunTrace | null;
  traceForbidden: boolean;
}

export function RunDetailPage() {
  const { id = '' } = useParams();
  const { can } = useAuth();
  const toast = useToast();
  const detail = useAsync<DetailData>(async () => {
    const [run, events] = await Promise.all([api<Run>(`/v1/runs/${id}`), fetchAllEvents(id)]);
    let trace: RunTrace | null = null;
    let traceForbidden = false;
    try {
      trace = await api<RunTrace>(`/v1/observability/runs/${id}/trace`);
    } catch (err) {
      traceForbidden = isForbidden(err);
    }
    return { run, events, trace, traceForbidden };
  }, [id]);

  const cancel = async () => {
    try {
      await api<Run>(`/v1/runs/${id}/cancel`, { method: 'POST' });
      toast('Cancel requested', 'info');
      detail.reload();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Cancel failed', 'bad');
    }
  };

  if (detail.forbidden) return <NotPermitted permission="runs:read" />;
  if (detail.error !== null) return <ErrorBanner error={detail.error} onRetry={detail.reload} />;
  if (detail.loading || !detail.data) return <Skeleton lines={8} />;

  const { run, events, trace, traceForbidden } = detail.data;
  const answer = extractAnswer(run.output) ?? extractAnswerFromEvents(events);
  const live = !['succeeded', 'failed', 'cancelled'].includes(run.status);

  return (
    <>
      <PageHeader
        eyebrow={<Link to="/runs">Run Timeline</Link>}
        title={`Run ${run.id.slice(0, 8)}`}
        subtitle={`${run.agent_name} · trace ${run.trace_id}`}
        actions={
          <>
            <StatusPill status={run.status} />
            {live && can('runs:cancel') && <button className="btn btn-bad" onClick={cancel}>Cancel run</button>}
          </>
        }
      />

      <div className="grid grid-4" style={{ marginBottom: 16 }}>
        <Card delay={0}><div className="kpi-label">Latency</div><div className="kpi-value">{formatMs(run.usage.latency_ms)}</div></Card>
        <Card delay={60}><div className="kpi-label">Model calls</div><div className="kpi-value">{run.usage.model_calls}</div><div className="kpi-hint">{run.usage.prompt_tokens} prompt · {run.usage.completion_tokens} completion tokens</div></Card>
        <Card delay={120}><div className="kpi-label">Tool calls</div><div className="kpi-value">{run.usage.tool_calls}</div></Card>
        <Card delay={180}><div className="kpi-label">Estimated cost</div><div className="kpi-value">{formatUsd(run.usage.estimated_cost_usd)}</div></Card>
      </div>

      {answer && (
        <Card title="Output" delay={200} aside={<UntrustedLabel />}>
          <div className="answer">{answer.answer}</div>
          {answer.citations.length > 0 && (
            <ul className="list" style={{ marginTop: 12 }}>
              {answer.citations.map((c) => (
                <li key={c.chunk_id} className="citation">
                  <code>{formatCitation(c.file_name, c.page)}</code>
                  <span className="small">{c.citation}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}
      {run.error_code && (
        <div className="banner banner-bad" role="alert">
          Run error: {run.error_code}. trace_id: {run.trace_id}
        </div>
      )}

      <div className="two-col">
        <Card title="Event timeline" delay={240}>
          {events.length === 0 ? <EmptyState title="No events recorded" /> : <RunEventTimeline events={events} />}
        </Card>
        <Card title="Trace waterfall" delay={300}>
          {traceForbidden ? (
            <NotPermitted permission="observability:read" />
          ) : trace ? (
            <TraceWaterfall spans={trace.spans} />
          ) : (
            <EmptyState title="No trace available" />
          )}
        </Card>
      </div>
    </>
  );
}

function extractAnswer(output: Record<string, unknown> | null): RunAnswer | null {
  if (!output || typeof output.answer !== 'string') return null;
  return { answer: output.answer, citations: Array.isArray(output.citations) ? (output.citations as RunAnswer['citations']) : [] };
}

function extractAnswerFromEvents(events: RunEvent[]): RunAnswer | null {
  const done = [...events].reverse().find((e) => e.event_type === 'run.succeeded');
  return done ? extractAnswer(done.data.output as Record<string, unknown>) : null;
}

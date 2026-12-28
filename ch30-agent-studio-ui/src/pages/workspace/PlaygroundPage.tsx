import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { api, formatApiError, newUuid } from '../../api/client';
import { streamRunEvents } from '../../api/sse';
import type { Agent, Page, Run, RunAnswer, RunEvent } from '../../api/types';
import { useAuth } from '../../auth/AuthContext';
import { RunEventTimeline } from '../../components/RunTimeline';
import { Card, EmptyState, ErrorBanner, NotPermitted, PageHeader, StatusPill, UntrustedLabel, useToast } from '../../components/ui';
import { Icon } from '../../components/icons';
import { useAsync } from '../../hooks/useAsync';
import { formatCitation } from '../../lib/helpers';

const TERMINAL = ['run.succeeded', 'run.failed', 'run.cancelled'];

export function PlaygroundPage() {
  const { can } = useAuth();
  const toast = useToast();
  const agents = useAsync(() => api<Page<Agent>>('/v1/agents', { query: { limit: 100 } }), []);
  const activeAgents = (agents.data?.items ?? []).filter((a) => a.status === 'active');

  const [agentId, setAgentId] = useState('');
  const [message, setMessage] = useState('');
  const [collections, setCollections] = useState('');
  const [idemKey, setIdemKey] = useState(() => newUuid());
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<unknown>(null);

  const [run, setRun] = useState<Run | null>(null);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [answer, setAnswer] = useState<RunAnswer | null>(null);
  const [status, setStatus] = useState<string>('');
  const [reconnects, setReconnects] = useState(0);
  const [streamError, setStreamError] = useState<unknown>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => () => abortRef.current?.abort(), []);

  useEffect(() => {
    if (!agentId && activeAgents.length > 0) setAgentId(activeAgents[0].id);
  }, [agentId, activeAgents]);

  const start = async (e: FormEvent) => {
    e.preventDefault();
    abortRef.current?.abort();
    setSubmitting(true);
    setSubmitError(null);
    setStreamError(null);
    setEvents([]);
    setAnswer(null);
    setReconnects(0);
    try {
      const ids = collections.split(',').map((s) => s.trim()).filter(Boolean);
      const created = await api<Run>(`/v1/agents/${agentId}/runs`, {
        method: 'POST',
        headers: { 'Idempotency-Key': idemKey },
        body: { input: { message, ...(ids.length ? { collection_ids: ids } : {}) } },
      });
      setRun(created);
      setStatus(created.status);
      setIdemKey(newUuid());
      toast(`Run ${created.id.slice(0, 8)} accepted`, 'info');
      void follow(created.id);
    } catch (err) {
      setSubmitError(err);
    } finally {
      setSubmitting(false);
    }
  };

  const follow = async (runId: string) => {
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      const terminal = await streamRunEvents(runId, {
        signal: controller.signal,
        onEvent: (ev) => {
          setEvents((prev) => (prev.some((p) => p.seq === ev.seq) ? prev : [...prev, ev]));
          if (ev.event_type === 'run.succeeded') {
            const out = ev.data.output as RunAnswer | undefined;
            if (out && typeof out.answer === 'string') setAnswer({ answer: out.answer, citations: out.citations ?? [] });
          }
          if (TERMINAL.includes(ev.event_type)) setStatus(ev.event_type.replace('run.', ''));
          else if (ev.event_type === 'run.waiting_approval') setStatus('waiting_approval');
        },
        onReconnect: (n) => setReconnects(n),
      });
      if (controller.signal.aborted) return;
      // Fall back to the run record when the stream ended without a terminal frame.
      const finalRun = await api<Run>(`/v1/runs/${runId}`);
      setRun(finalRun);
      setStatus(terminal ? terminal.replace('run.', '') : finalRun.status);
      if (finalRun.output && typeof finalRun.output === 'object' && 'answer' in finalRun.output) {
        setAnswer(finalRun.output as unknown as RunAnswer);
      }
    } catch (err) {
      if (!controller.signal.aborted) setStreamError(err);
    }
  };

  const cancel = async () => {
    if (!run) return;
    try {
      const updated = await api<Run>(`/v1/runs/${run.id}/cancel`, { method: 'POST' });
      setRun(updated);
      setStatus(updated.status);
      toast('Cancel requested', 'info');
    } catch (err) {
      toast(formatApiError(err), 'bad');
    }
  };

  const live = status !== '' && !['succeeded', 'failed', 'cancelled'].includes(status);
  const lastEvent = events[events.length - 1];

  if (agents.forbidden) return <NotPermitted permission="agents:read" />;

  return (
    <>
      <PageHeader
        eyebrow="Workspace"
        title="Playground"
        subtitle="Send a message to an active agent and watch its run stream in real time. Answers and citations are shown as plain text."
      />
      <div className="playground-grid">
        <Card title="Request" delay={0}>
          <ErrorBanner error={submitError} />
          {agents.error !== null && <ErrorBanner error={agents.error} onRetry={agents.reload} />}
          {activeAgents.length === 0 && !agents.loading ? (
            <EmptyState title="No active agents" text="Publish an agent from the catalogue first." icon="agents" />
          ) : null}
          <form onSubmit={start} noValidate>
            <div className="field">
              <label htmlFor="pg-agent">Agent</label>
              <select id="pg-agent" value={agentId} onChange={(e) => setAgentId(e.target.value)} disabled={activeAgents.length === 0}>
                {activeAgents.map((a) => (
                  <option key={a.id} value={a.id}>{a.name} (v{a.version})</option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="pg-message">Message</label>
              <textarea id="pg-message" value={message} onChange={(e) => setMessage(e.target.value)} required maxLength={4000} />
            </div>
            <div className="field">
              <label htmlFor="pg-collections">Collection ids (optional, comma separated)</label>
              <input id="pg-collections" value={collections} onChange={(e) => setCollections(e.target.value)} placeholder="col_123, col_456" />
            </div>
            <div className="field">
              <label htmlFor="pg-idem">Idempotency-Key</label>
              <div className="row">
                <input id="pg-idem" value={idemKey} onChange={(e) => setIdemKey(e.target.value)} className="mono" style={{ flex: 1 }} />
                <button type="button" className="btn btn-ghost btn-sm" onClick={() => setIdemKey(newUuid())}>Regenerate</button>
              </div>
              <p className="hint">Retrying with the same key returns the original run instead of starting a new one.</p>
            </div>
            <div className="row">
              <button type="submit" className="btn btn-primary" disabled={!agentId || !message.trim() || submitting || !can('runs:create')}>
                <Icon name="send" size={16} /> {submitting ? 'Starting...' : 'Run agent'}
              </button>
              {run && live && can('runs:cancel') && (
                <button type="button" className="btn btn-bad" onClick={cancel}><Icon name="stop" size={14} /> Cancel</button>
              )}
            </div>
          </form>
        </Card>

        <div className="stack">
          <Card
            title="Live run events"
            delay={80}
            aside={
              run ? (
                <div className="row">
                  {live && <span className="pulse-dot" aria-hidden="true" />}
                  <StatusPill status={status || run.status} />
                  <Link to={`/runs/${run.id}`} className="small">Details</Link>
                </div>
              ) : undefined
            }
          >
            {streamError !== null && <ErrorBanner error={streamError} />}
            {reconnects > 0 && <p className="small muted">Connection interrupted. Reconnecting (attempt {reconnects}) from event {lastEvent?.seq ?? 0}.</p>}
            <div aria-live="polite" aria-atomic="false" className="sr-only">
              {lastEvent ? `${events.length} events. Latest: ${lastEvent.event_type}` : ''}
            </div>
            {run ? (
              <RunEventTimeline events={events} live={live} />
            ) : (
              <EmptyState title="Nothing running" text="Submit a message to see the agent's steps appear here." icon="runs" />
            )}
          </Card>

          {(answer || (run && status === 'succeeded')) && (
            <Card title="Final answer" delay={120} aside={<UntrustedLabel />}>
              <div className="answer" data-testid="answer">{answer?.answer ?? 'No answer text was returned.'}</div>
              {answer && answer.citations.length > 0 && (
                <>
                  <h3 style={{ marginTop: 14 }}>Citations</h3>
                  <ul className="list">
                    {answer.citations.map((c) => (
                      <li key={c.chunk_id} className="citation">
                        <code>{formatCitation(c.file_name, c.page)}</code>
                        <span className="small muted">chunk {c.chunk_id}</span>
                        <span className="small">{c.citation}</span>
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </Card>
          )}
          {status === 'failed' && run && (
            <div className="banner banner-bad" role="alert">
              Run failed{run.error_code ? `: ${run.error_code}` : ''}. trace_id: {run.trace_id}
            </div>
          )}
        </div>
      </div>
    </>
  );
}

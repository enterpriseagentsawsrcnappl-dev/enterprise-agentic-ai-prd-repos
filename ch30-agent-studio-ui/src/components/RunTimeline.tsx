import type { RunEvent, TraceSpan } from '../api/types';
import { eventKind, formatMs, summarizeEvent } from '../lib/helpers';

export const KIND_LABEL: Record<string, string> = {
  agent: 'Agent',
  memory: 'Memory',
  knowledge: 'Knowledge',
  model: 'Model',
  policy: 'Policy',
  tool: 'Tool',
  approval: 'Approval',
  terminal: 'Terminal',
};

/** Vertical timeline of run events. Each item slides in; colour encodes the event kind. */
export function RunEventTimeline({ events, live = false }: { events: RunEvent[]; live?: boolean }) {
  if (events.length === 0) {
    return <p className="muted">No events yet.</p>;
  }
  return (
    <ol className="timeline" aria-label="Run events">
      {events.map((ev, i) => {
        const kind = eventKind(ev.event_type);
        return (
          <li
            key={ev.event_id || ev.seq}
            className={`timeline-item kind-${kind}`}
            style={{ animationDelay: `${Math.min(i, 12) * 40}ms` }}
          >
            <span className="timeline-node" aria-hidden="true" />
            <div className="timeline-card">
              <div className="timeline-head">
                <span className={`kind-tag kind-${kind}`}>{KIND_LABEL[kind]}</span>
                <code className="event-type">{ev.event_type}</code>
                <span className="seq">#{ev.seq}</span>
              </div>
              <p className="timeline-summary">{summarizeEvent(ev)}</p>
              <time className="muted small" dateTime={ev.occurred_at}>{new Date(ev.occurred_at).toLocaleTimeString()}</time>
            </div>
          </li>
        );
      })}
      {live && (
        <li className="timeline-live" aria-hidden="true">
          <span className="pulse-dot" /> streaming
        </li>
      )}
    </ol>
  );
}

/** Horizontal waterfall of trace spans. Bars grow from left to right on mount. */
export function TraceWaterfall({ spans }: { spans: TraceSpan[] }) {
  if (spans.length === 0) return <p className="muted">No spans recorded for this run.</p>;
  const total = Math.max(1, ...spans.map((s) => s.start_ms + s.duration_ms));
  return (
    <div className="waterfall" role="table" aria-label="Trace waterfall">
      <div className="wf-row wf-head" role="row">
        <span role="columnheader">Span</span>
        <span role="columnheader">Timeline</span>
        <span role="columnheader">Duration</span>
      </div>
      {spans.map((s, i) => {
        const left = (s.start_ms / total) * 100;
        const width = Math.max(0.8, (s.duration_ms / total) * 100);
        return (
          <div className="wf-row" role="row" key={`${s.name}-${i}`}>
            <span role="cell" className="wf-name">
              <span className={`kind-tag kind-${s.kind === 'run' ? 'agent' : s.kind === 'knowledge' ? 'knowledge' : s.kind}`}>{s.kind}</span>
              {s.name}
              {s.status !== 'ok' && <span className={`pill pill-${s.status === 'denied' ? 'warn' : 'bad'} pill-inline`}>{s.status}</span>}
            </span>
            <span role="cell" className="wf-track">
              <span
                className={`wf-bar wf-${s.status}`}
                style={{ left: `${left}%`, width: `${width}%`, animationDelay: `${i * 70}ms` }}
                title={`${s.name}: start ${formatMs(s.start_ms)}, duration ${formatMs(s.duration_ms)}`}
              />
            </span>
            <span role="cell" className="wf-dur">{formatMs(s.duration_ms)}</span>
          </div>
        );
      })}
    </div>
  );
}

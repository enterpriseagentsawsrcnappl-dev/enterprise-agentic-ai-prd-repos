import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { RunEventTimeline, TraceWaterfall } from './RunTimeline';
import { makeEvent, TRACE } from '../test/fixtures';

describe('RunEventTimeline', () => {
  it('shows an empty message when there are no events', () => {
    render(<RunEventTimeline events={[]} />);
    expect(screen.getByText('No events yet.')).toBeTruthy();
  });

  it('lists each event with its kind, type, sequence and a readable summary', () => {
    render(
      <RunEventTimeline
        events={[
          makeEvent(1, 'run.queued'),
          makeEvent(2, 'tool.call.completed', { tool_name: 'search_docs', status: 'ok' }),
          makeEvent(3, 'policy.decision', { decision: 'deny', reason: 'financial' }),
        ]}
      />,
    );
    const items = screen.getAllByRole('listitem');
    expect(items).toHaveLength(3);
    expect(screen.getByText('tool.call.completed')).toBeTruthy();
    expect(screen.getByText('search_docs - ok')).toBeTruthy();
    expect(screen.getByText('deny: financial')).toBeTruthy();
    expect(screen.getByText('#2')).toBeTruthy();
    expect(screen.getByText('Policy')).toBeTruthy();
  });

  it('shows the streaming indicator only while the run is live', () => {
    const { rerender } = render(<RunEventTimeline events={[makeEvent(1, 'run.started')]} live />);
    expect(screen.getByText('streaming')).toBeTruthy();
    rerender(<RunEventTimeline events={[makeEvent(1, 'run.started')]} />);
    expect(screen.queryByText('streaming')).toBeNull();
  });

  it('renders event payload text as plain text, never as markup', () => {
    render(<RunEventTimeline events={[makeEvent(1, 'policy.decision', { decision: '<img src=x onerror=alert(1)>' })]} />);
    expect(document.querySelector('img')).toBeNull();
    expect(screen.getByText('<img src=x onerror=alert(1)>', { exact: false })).toBeTruthy();
  });
});

describe('TraceWaterfall', () => {
  it('shows an empty message when the run has no spans', () => {
    render(<TraceWaterfall spans={[]} />);
    expect(screen.getByText('No spans recorded for this run.')).toBeTruthy();
  });

  it('renders one row per span with its duration and a non-ok status badge', () => {
    render(<TraceWaterfall spans={TRACE.spans} />);
    expect(screen.getByRole('table', { name: 'Trace waterfall' })).toBeTruthy();
    expect(screen.getByText('agent.run')).toBeTruthy();
    expect(screen.getByText('850 ms')).toBeTruthy();
    expect(screen.getByText('denied')).toBeTruthy();
    expect(screen.queryByText('ok')).toBeNull();
  });

  it('labels each bar with its span name and timings', () => {
    const { container } = render(<TraceWaterfall spans={TRACE.spans} />);
    const bars = container.querySelectorAll('.wf-bar');
    expect(bars).toHaveLength(3);
    expect(bars[1].getAttribute('title')).toBe('knowledge.search: start 20 ms, duration 120 ms');
  });
});

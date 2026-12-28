import { fireEvent, screen, waitFor } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { RunDetailPage, fetchAllEvents } from './RunDetailPage';
import { mockFetch, reply, type Routes } from '../../test/fetchMock';
import { ADMIN_USER, ANSWER, makeEvent, makeRun, READER_USER, TRACE } from '../../test/fixtures';
import { renderWithProviders } from '../../test/render';

const RUN_ID = 'run-abcdef123456';
const PATH = '/runs/:id';
const ROUTE = `/runs/${RUN_ID}`;

const EVENTS = [makeEvent(1, 'run.queued'), makeEvent(2, 'tool.call.completed', { tool_name: 'search_docs', status: 'ok' }), makeEvent(3, 'run.succeeded', { output: ANSWER })];

function detailRoutes(run = makeRun({ output: ANSWER }), extra: Routes = []) {
  return [
    ['GET', `/v1/runs/${RUN_ID}`, reply(run)],
    ['GET', `/v1/runs/${RUN_ID}/events`, reply({ items: EVENTS, next_cursor: null })],
    ['GET', `/v1/observability/runs/${RUN_ID}/trace`, reply(TRACE)],
    ...extra,
  ] as Routes;
}

describe('RunDetailPage', () => {
  it('shows the run header, usage figures and the trace id', async () => {
    mockFetch(detailRoutes());
    renderWithProviders(<RunDetailPage />, { route: ROUTE, path: PATH, user: ADMIN_USER });
    expect(await screen.findByRole('heading', { name: 'Run run-abcd' })).toBeTruthy();
    expect(screen.getByText('Research Assistant · trace trace-run-1')).toBeTruthy();
    expect(screen.getAllByText('850 ms').length).toBeGreaterThan(0);
    expect(screen.getByText('120 prompt · 40 completion tokens')).toBeTruthy();
    expect(screen.getByText('$0.0123')).toBeTruthy();
    expect(screen.getByText('succeeded')).toBeTruthy();
  });

  it('shows the answer and its citations marked as untrusted', async () => {
    mockFetch(detailRoutes());
    renderWithProviders(<RunDetailPage />, { route: ROUTE, path: PATH, user: ADMIN_USER });
    expect(await screen.findByText(ANSWER.answer)).toBeTruthy();
    expect(screen.getByText('untrusted content')).toBeTruthy();
    expect(screen.getByText('refund-policy.pdf#2')).toBeTruthy();
    expect(screen.getByText('Section 3')).toBeTruthy();
  });

  it('takes the answer from the run.succeeded event when the run record has no output', async () => {
    mockFetch(detailRoutes(makeRun({ output: null })));
    renderWithProviders(<RunDetailPage />, { route: ROUTE, path: PATH, user: ADMIN_USER });
    expect(await screen.findByText(ANSWER.answer)).toBeTruthy();
  });

  it('renders the event timeline and the trace waterfall', async () => {
    mockFetch(detailRoutes());
    renderWithProviders(<RunDetailPage />, { route: ROUTE, path: PATH, user: ADMIN_USER });
    expect(await screen.findByRole('list', { name: 'Run events' })).toBeTruthy();
    expect(screen.getByText('tool.call.completed')).toBeTruthy();
    expect(screen.getByRole('table', { name: 'Trace waterfall' })).toBeTruthy();
    expect(screen.getByText('tool.refund')).toBeTruthy();
  });

  it('pages through every event using the sequence cursor', async () => {
    const http = mockFetch([
      ['GET', `/v1/runs/${RUN_ID}`, reply(makeRun())],
      [
        'GET',
        `/v1/runs/${RUN_ID}/events`,
        (call) => (call.query.get('after') ? reply({ items: [EVENTS[2]], next_cursor: null }) : reply({ items: EVENTS.slice(0, 2), next_cursor: '2' })),
      ],
      ['GET', `/v1/observability/runs/${RUN_ID}/trace`, reply(TRACE)],
    ]);
    renderWithProviders(<RunDetailPage />, { route: ROUTE, path: PATH, user: ADMIN_USER });
    await screen.findByText('run.succeeded');
    const eventCalls = http.to('GET', `/v1/runs/${RUN_ID}/events`);
    expect(eventCalls.map((c) => c.query.get('after'))).toEqual([null, '2']);
    expect(eventCalls[0].query.get('limit')).toBe('200');
  });

  it('cancels a live run and reloads the page', async () => {
    const http = mockFetch(
      detailRoutes(makeRun({ status: 'running', output: null }), [['POST', `/v1/runs/${RUN_ID}/cancel`, reply(makeRun({ status: 'cancelled' }))]]),
    );
    renderWithProviders(<RunDetailPage />, { route: ROUTE, path: PATH, user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'Cancel run' }));
    expect(await screen.findByText('Cancel requested')).toBeTruthy();
    await waitFor(() => expect(http.to('GET', `/v1/runs/${RUN_ID}`)).toHaveLength(2));
  });

  it('does not offer cancel for a finished run', async () => {
    mockFetch(detailRoutes());
    renderWithProviders(<RunDetailPage />, { route: ROUTE, path: PATH, user: ADMIN_USER });
    await screen.findByText(ANSWER.answer);
    expect(screen.queryByRole('button', { name: 'Cancel run' })).toBeNull();
  });

  it('reports a cancel failure as a toast', async () => {
    mockFetch(detailRoutes(makeRun({ status: 'running', output: null }), [['POST', `/v1/runs/${RUN_ID}/cancel`, reply({ code: 'conflict', message: 'Run already finished', trace_id: 't' }, 409)]]));
    renderWithProviders(<RunDetailPage />, { route: ROUTE, path: PATH, user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'Cancel run' }));
    expect(await screen.findByText('Run already finished')).toBeTruthy();
  });

  it('shows the run error code with its trace id', async () => {
    mockFetch(detailRoutes(makeRun({ status: 'failed', error_code: 'tool_timeout', output: null, trace_id: 'trace-err-7' })));
    renderWithProviders(<RunDetailPage />, { route: ROUTE, path: PATH, user: ADMIN_USER });
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain('tool_timeout');
    expect(alert.textContent).toContain('trace-err-7');
  });

  it('says when the trace is not permitted for this user', async () => {
    mockFetch(detailRoutes(makeRun(), [])
      .filter((r) => r[1] !== `/v1/observability/runs/${RUN_ID}/trace`)
      .concat([['GET', `/v1/observability/runs/${RUN_ID}/trace`, reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)]]));
    renderWithProviders(<RunDetailPage />, { route: ROUTE, path: PATH, user: READER_USER });
    expect(await screen.findByText(/"observability:read" permission/)).toBeTruthy();
  });

  it('shows an empty trace message when the run has no trace', async () => {
    mockFetch(
      detailRoutes()
        .filter((r) => r[1] !== `/v1/observability/runs/${RUN_ID}/trace`)
        .concat([['GET', `/v1/observability/runs/${RUN_ID}/trace`, reply({ run_id: RUN_ID, trace_id: 'x', spans: [] })]]),
    );
    renderWithProviders(<RunDetailPage />, { route: ROUTE, path: PATH, user: ADMIN_USER });
    expect(await screen.findByText('No spans recorded for this run.')).toBeTruthy();
  });

  it('shows not-permitted when the run itself is forbidden', async () => {
    mockFetch([
      ['GET', `/v1/runs/${RUN_ID}`, reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)],
      ['GET', `/v1/runs/${RUN_ID}/events`, reply({ items: [], next_cursor: null })],
    ]);
    renderWithProviders(<RunDetailPage />, { route: ROUTE, path: PATH, user: READER_USER });
    expect(await screen.findByText('Not permitted')).toBeTruthy();
  });

  it('shows the load error with retry when the run cannot be fetched', async () => {
    mockFetch([
      ['GET', `/v1/runs/${RUN_ID}`, reply({ code: 'not_found', message: 'Run not found', trace_id: 'tr-nf' }, 404)],
      ['GET', `/v1/runs/${RUN_ID}/events`, reply({ items: [], next_cursor: null })],
    ]);
    renderWithProviders(<RunDetailPage />, { route: ROUTE, path: PATH, user: ADMIN_USER });
    expect((await screen.findByRole('alert')).textContent).toContain('Run not found');
  });
});

describe('fetchAllEvents', () => {
  it('stops when a page comes back empty even if a cursor is present', async () => {
    mockFetch([['GET', '/v1/runs/run-x/events', reply({ items: [], next_cursor: 'loop' })]]);
    await expect(fetchAllEvents('run-x')).resolves.toEqual([]);
  });
});

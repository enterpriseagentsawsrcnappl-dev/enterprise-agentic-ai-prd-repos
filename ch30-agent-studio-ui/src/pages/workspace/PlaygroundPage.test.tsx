import { fireEvent, screen, waitFor } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { PlaygroundPage } from './PlaygroundPage';
import { mockFetch, reply, type Routes } from '../../test/fetchMock';
import { ADMIN_USER, ANSWER, makeAgent, makeEvent, makeRun, READER_USER } from '../../test/fixtures';
import { renderWithProviders } from '../../test/render';
import type { RunEvent } from '../../api/types';

const RUN_ID = 'run-abcdef123456';
const ACTIVE = makeAgent();
const DRAFT = makeAgent({ id: 'agent-2', name: 'Draft Bot', status: 'draft' });

function sse(events: RunEvent[]): Response {
  const text = events.map((e) => `id: ${e.seq}\nevent: ${e.event_type}\ndata: ${JSON.stringify(e)}\n\n`).join('');
  return new Response(text, { status: 200, headers: { 'content-type': 'text/event-stream' } });
}

/** A stream that delivers the first frames and then stays open, like a live run. */
function openStream(events: RunEvent[]): Response {
  const encoder = new TextEncoder();
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const e of events) controller.enqueue(encoder.encode(`id: ${e.seq}\nevent: ${e.event_type}\ndata: ${JSON.stringify(e)}\n\n`));
    },
  });
  return new Response(body, { status: 200, headers: { 'content-type': 'text/event-stream' } });
}

function agentRoutes(items = [ACTIVE, DRAFT]) {
  return [['GET', '/v1/agents', reply({ items, next_cursor: null })]] as Routes;
}

function typeMessage(text: string) {
  fireEvent.change(screen.getByLabelText('Message'), { target: { value: text } });
}

describe('PlaygroundPage', () => {
  it('offers only active agents and disables the run button until a message is typed', async () => {
    mockFetch(agentRoutes());
    renderWithProviders(<PlaygroundPage />, { user: ADMIN_USER });
    const select = (await screen.findByLabelText('Agent')) as HTMLSelectElement;
    expect(Array.from(select.options).map((o) => o.textContent)).toEqual(['Research Assistant (v3)']);
    const run = screen.getByRole('button', { name: /Run agent/ });
    expect(run.hasAttribute('disabled')).toBe(true);
    typeMessage('What is our refund policy?');
    expect(run.hasAttribute('disabled')).toBe(false);
  });

  it('explains that nothing can run when no agent is active', async () => {
    mockFetch(agentRoutes([DRAFT]));
    renderWithProviders(<PlaygroundPage />, { user: ADMIN_USER });
    expect(await screen.findByText('No active agents')).toBeTruthy();
    expect((screen.getByLabelText('Agent') as HTMLSelectElement).disabled).toBe(true);
  });

  it('starts a run with an idempotency key, follows the stream and shows the cited answer', async () => {
    const http = mockFetch([
      ...agentRoutes(),
      ['POST', '/v1/agents/agent-1/runs', reply(makeRun({ status: 'queued' }), 202)],
      [
        'GET',
        `/v1/runs/${RUN_ID}/events/stream`,
        () =>
          sse([
            makeEvent(1, 'run.queued'),
            makeEvent(2, 'knowledge.retrieved', { hits: 2 }),
            makeEvent(3, 'run.succeeded', { output: ANSWER }),
          ]),
      ],
      ['GET', `/v1/runs/${RUN_ID}`, reply(makeRun({ output: ANSWER }))],
    ]);
    renderWithProviders(<PlaygroundPage />, { user: ADMIN_USER });
    await screen.findByLabelText('Agent');
    typeMessage('What is our refund policy?');
    fireEvent.change(screen.getByLabelText(/Collection ids/), { target: { value: ' col_1, ,col_2 ' } });
    fireEvent.click(screen.getByRole('button', { name: /Run agent/ }));

    const answer = await screen.findByTestId('answer');
    expect(answer.textContent).toBe(ANSWER.answer);
    expect(screen.getByText('refund-policy.pdf#2')).toBeTruthy();
    expect(screen.getByText('chunk chk-9')).toBeTruthy();
    expect(screen.getByText('untrusted content')).toBeTruthy();

    const [create] = http.to('POST', '/v1/agents/agent-1/runs');
    expect(create.body).toEqual({ input: { message: 'What is our refund policy?', collection_ids: ['col_1', 'col_2'] } });
    expect(create.headers['idempotency-key']).toMatch(/^[0-9a-f-]{36}$/);

    expect(screen.getByText('knowledge.retrieved')).toBeTruthy();
    await waitFor(() => expect(http.to('GET', `/v1/runs/${RUN_ID}`)).toHaveLength(1));
    await waitFor(() => expect(document.querySelector('.pill[data-status="succeeded"]')).not.toBeNull());
  });

  it('shows the terminal status as a plain status name once the run succeeds', async () => {
    mockFetch([
      ...agentRoutes(),
      ['POST', '/v1/agents/agent-1/runs', reply(makeRun({ status: 'queued' }), 202)],
      ['GET', `/v1/runs/${RUN_ID}/events/stream`, () => sse([makeEvent(1, 'run.succeeded', { output: ANSWER })])],
      ['GET', `/v1/runs/${RUN_ID}`, reply(makeRun({ output: ANSWER }))],
    ]);
    renderWithProviders(<PlaygroundPage />, { user: ADMIN_USER });
    await screen.findByLabelText('Agent');
    typeMessage('hi');
    fireEvent.click(screen.getByRole('button', { name: /Run agent/ }));
    await screen.findByTestId('answer');
    // The pill must read "succeeded", not the raw event name, and the run is no longer live.
    await waitFor(() => expect(document.querySelector('.pill[data-status="succeeded"]')).not.toBeNull());
    expect(document.querySelector('[data-status="run.succeeded"]')).toBeNull();
    expect(screen.queryByText('streaming')).toBeNull();
  });

  it('reports a failed run with its error code and trace id', async () => {
    mockFetch([
      ...agentRoutes(),
      ['POST', '/v1/agents/agent-1/runs', reply(makeRun({ status: 'queued' }), 202)],
      ['GET', `/v1/runs/${RUN_ID}/events/stream`, () => sse([makeEvent(1, 'run.failed', { error_code: 'policy_denied' })])],
      ['GET', `/v1/runs/${RUN_ID}`, reply(makeRun({ status: 'failed', error_code: 'policy_denied', trace_id: 'trace-fail-9' }))],
    ]);
    renderWithProviders(<PlaygroundPage />, { user: ADMIN_USER });
    await screen.findByLabelText('Agent');
    typeMessage('delete everything');
    fireEvent.click(screen.getByRole('button', { name: /Run agent/ }));
    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('Run failed: policy_denied'));
    expect(screen.getByRole('alert').textContent).toContain('trace-fail-9');
  });

  it('shows a start error when the run request is refused', async () => {
    mockFetch([
      ...agentRoutes(),
      ['POST', '/v1/agents/agent-1/runs', reply({ code: 'quota_exceeded', message: 'Too many concurrent runs', trace_id: 'tr-q' }, 429)],
    ]);
    renderWithProviders(<PlaygroundPage />, { user: ADMIN_USER });
    await screen.findByLabelText('Agent');
    typeMessage('hello');
    fireEvent.click(screen.getByRole('button', { name: /Run agent/ }));
    expect((await screen.findByRole('alert')).textContent).toContain('Too many concurrent runs');
    expect(screen.getByRole('button', { name: /Run agent/ })).toBeTruthy();
  });

  it('cancels a live run from the request card', async () => {
    const http = mockFetch([
      ...agentRoutes(),
      ['POST', '/v1/agents/agent-1/runs', reply(makeRun({ status: 'running' }), 202)],
      ['GET', `/v1/runs/${RUN_ID}/events/stream`, () => openStream([makeEvent(1, 'run.started')])],
      ['POST', `/v1/runs/${RUN_ID}/cancel`, reply(makeRun({ status: 'cancelled' }))],
    ]);
    renderWithProviders(<PlaygroundPage />, { user: ADMIN_USER });
    await screen.findByLabelText('Agent');
    typeMessage('long task');
    fireEvent.click(screen.getByRole('button', { name: /Run agent/ }));
    fireEvent.click(await screen.findByRole('button', { name: /Cancel/ }));
    expect(await screen.findByText('Cancel requested')).toBeTruthy();
    expect(http.to('POST', `/v1/runs/${RUN_ID}/cancel`)).toHaveLength(1);
  });

  it('shows the reconnect notice and the live streaming marker while a run is in progress', async () => {
    mockFetch([
      ...agentRoutes(),
      ['POST', '/v1/agents/agent-1/runs', reply(makeRun({ status: 'queued' }), 202)],
      ['GET', `/v1/runs/${RUN_ID}/events/stream`, () => openStream([makeEvent(1, 'run.queued')])],
    ]);
    renderWithProviders(<PlaygroundPage />, { user: ADMIN_USER });
    await screen.findByLabelText('Agent');
    typeMessage('watch me');
    fireEvent.click(screen.getByRole('button', { name: /Run agent/ }));
    expect(await screen.findByText('streaming')).toBeTruthy();
    expect(screen.getByText('1 events. Latest: run.queued', { exact: false })).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Details' }).getAttribute('href')).toBe(`/runs/${RUN_ID}`);
  });

  it('keeps the run button disabled for a reader without run permission', async () => {
    mockFetch(agentRoutes());
    renderWithProviders(<PlaygroundPage />, { user: { ...READER_USER, permissions: ['agents:read'] } });
    await screen.findByLabelText('Agent');
    typeMessage('hello');
    expect(screen.getByRole('button', { name: /Run agent/ }).hasAttribute('disabled')).toBe(true);
  });

  it('regenerates the idempotency key on request', async () => {
    mockFetch(agentRoutes());
    renderWithProviders(<PlaygroundPage />, { user: ADMIN_USER });
    const field = (await screen.findByLabelText('Idempotency-Key')) as HTMLInputElement;
    const before = field.value;
    expect(before).toMatch(/^[0-9a-f-]{36}$/);
    fireEvent.click(screen.getByRole('button', { name: 'Regenerate' }));
    expect(field.value).not.toBe(before);
  });

  it('shows the agent list error with retry', async () => {
    mockFetch([['GET', '/v1/agents', reply({ code: 'internal', message: 'Catalogue unavailable', trace_id: 't' }, 500)]]);
    renderWithProviders(<PlaygroundPage />, { user: ADMIN_USER });
    expect((await screen.findByRole('alert')).textContent).toContain('Catalogue unavailable');
  });

  it('shows not-permitted when the agent catalogue is forbidden', async () => {
    mockFetch([['GET', '/v1/agents', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)]]);
    renderWithProviders(<PlaygroundPage />, { user: ADMIN_USER });
    expect(await screen.findByText('Not permitted')).toBeTruthy();
  });
});

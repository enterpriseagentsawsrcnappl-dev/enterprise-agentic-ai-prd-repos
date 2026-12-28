import { describe, expect, it, vi } from 'vitest';
import { streamRunEvents } from './sse';
import { setToken } from './client';
import { mockFetch, reply } from '../test/fetchMock';
import { makeEvent } from '../test/fixtures';
import type { RunEvent } from './types';

function sseFrame(ev: RunEvent): string {
  return `id: ${ev.seq}\nevent: ${ev.event_type}\ndata: ${JSON.stringify(ev)}\n\n`;
}

function streamResponse(chunks: string[]): Response {
  const encoder = new TextEncoder();
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  });
  return new Response(body, { status: 200, headers: { 'content-type': 'text/event-stream' } });
}

const queued = makeEvent(1, 'run.queued');
const started = makeEvent(2, 'run.started');
const succeeded = makeEvent(3, 'run.succeeded', { output: { answer: 'done', citations: [] } });

describe('streamRunEvents', () => {
  it('delivers each event and resolves with the terminal status', async () => {
    setToken('stream-token');
    const http = mockFetch([
      ['GET', '/v1/runs/run-1/events/stream', () => streamResponse([sseFrame(queued), sseFrame(started), sseFrame(succeeded)])],
    ]);
    const seen: RunEvent[] = [];
    const result = await streamRunEvents('run-1', {
      signal: new AbortController().signal,
      onEvent: (ev) => seen.push(ev),
    });
    expect(result).toBe('run.succeeded');
    expect(seen.map((e) => e.seq)).toEqual([1, 2, 3]);
    const [call] = http.to('GET', '/v1/runs/run-1/events/stream');
    expect(call.query.get('after')).toBe('0');
    expect(call.headers.authorization).toBe('Bearer stream-token');
    expect(call.headers.accept).toBe('text/event-stream');
  });

  it('reassembles a frame that arrives split across chunks', async () => {
    const whole = sseFrame(queued);
    const mid = Math.floor(whole.length / 2);
    mockFetch([
      ['GET', '/v1/runs/run-2/events/stream', () => streamResponse([whole.slice(0, mid), whole.slice(mid), sseFrame(succeeded)])],
    ]);
    const seen: number[] = [];
    await streamRunEvents('run-2', { signal: new AbortController().signal, onEvent: (ev) => seen.push(ev.seq) });
    expect(seen).toEqual([1, 3]);
  });

  it('skips data that is not an event object', async () => {
    mockFetch([
      ['GET', '/v1/runs/run-3/events/stream', () => streamResponse(['data: "text"\n\n', 'data: null\n\n', sseFrame(succeeded)])],
    ]);
    const seen: RunEvent[] = [];
    const result = await streamRunEvents('run-3', { signal: new AbortController().signal, onEvent: (ev) => seen.push(ev) });
    expect(seen.map((e) => e.event_type)).toEqual(['run.succeeded']);
    expect(result).toBe('run.succeeded');
  });

  it('resumes from the last seen sequence after the stream drops without a terminal event', async () => {
    const onReconnect = vi.fn();
    let attempt = 0;
    const http = mockFetch([
      [
        'GET',
        '/v1/runs/run-4/events/stream',
        () => {
          attempt += 1;
          return attempt === 1 ? streamResponse([sseFrame(queued), sseFrame(started)]) : streamResponse([sseFrame(succeeded)]);
        },
      ],
    ]);
    const result = await streamRunEvents('run-4', {
      signal: new AbortController().signal,
      onEvent: () => undefined,
      onReconnect,
      reconnectDelayMs: 0,
    });
    expect(result).toBe('run.succeeded');
    expect(onReconnect).toHaveBeenCalledWith(1);
    const calls = http.to('GET', '/v1/runs/run-4/events/stream');
    expect(calls[0].query.get('after')).toBe('0');
    expect(calls[1].query.get('after')).toBe('2');
  });

  it('gives up after the reconnect budget and resolves null', async () => {
    mockFetch([['GET', '/v1/runs/run-5/events/stream', reply({ code: 'unavailable', message: 'down', trace_id: 't' }, 503)]]);
    const onReconnect = vi.fn();
    const result = await streamRunEvents('run-5', {
      signal: new AbortController().signal,
      onEvent: () => undefined,
      onReconnect,
      maxReconnects: 2,
      reconnectDelayMs: 0,
    });
    expect(result).toBeNull();
    expect(onReconnect).toHaveBeenCalledTimes(2);
  });

  it('throws the API error for a client error such as 403', async () => {
    mockFetch([['GET', '/v1/runs/run-6/events/stream', reply({ code: 'forbidden', message: 'Not your run', trace_id: 'tr-6' }, 403)]]);
    await expect(
      streamRunEvents('run-6', { signal: new AbortController().signal, onEvent: () => undefined, reconnectDelayMs: 0 }),
    ).rejects.toMatchObject({ status: 403, traceId: 'tr-6' });
  });

  it('retries after a server error instead of failing', async () => {
    let attempt = 0;
    mockFetch([
      [
        'GET',
        '/v1/runs/run-7/events/stream',
        () => {
          attempt += 1;
          return attempt === 1 ? reply({ code: 'internal', message: 'boom', trace_id: 't' }, 500) : streamResponse([sseFrame(succeeded)]);
        },
      ],
    ]);
    const result = await streamRunEvents('run-7', { signal: new AbortController().signal, onEvent: () => undefined, reconnectDelayMs: 0 });
    expect(result).toBe('run.succeeded');
    expect(attempt).toBe(2);
  });

  it('stops quietly when the caller aborts', async () => {
    const controller = new AbortController();
    mockFetch([
      [
        'GET',
        '/v1/runs/run-8/events/stream',
        () => {
          controller.abort();
          throw new DOMException('aborted', 'AbortError');
        },
      ],
    ]);
    const result = await streamRunEvents('run-8', { signal: controller.signal, onEvent: () => undefined, reconnectDelayMs: 0 });
    expect(result).toBeNull();
  });

  it('sends no Authorization header when there is no token', async () => {
    const http = mockFetch([['GET', '/v1/runs/run-9/events/stream', () => streamResponse([sseFrame(succeeded)])]]);
    await streamRunEvents('run-9', { signal: new AbortController().signal, onEvent: () => undefined });
    expect(http.to('GET', '/v1/runs/run-9/events/stream')[0].headers.authorization).toBeUndefined();
  });
});

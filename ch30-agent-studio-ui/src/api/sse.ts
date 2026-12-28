import { ApiError, buildUrl, getToken, parseErrorBody, safeJson } from './client';
import type { RunEvent } from './types';

export interface SSEFrame {
  id: string | null;
  event: string | null;
  data: string;
}

export const TERMINAL_EVENTS = ['run.succeeded', 'run.failed', 'run.cancelled'] as const;

/**
 * Parses as many complete SSE frames as the buffer holds. A frame ends with a
 * blank line. Incomplete trailing text is returned in `rest` so the next chunk
 * can complete it. Comment lines (starting with ':') are ignored.
 */
export function parseSSEBuffer(buffer: string): { frames: SSEFrame[]; rest: string } {
  const normalized = buffer.replace(/\r\n/g, '\n').replace(/\r/g, '\n');
  const parts = normalized.split('\n\n');
  const rest = parts.pop() ?? '';
  const frames: SSEFrame[] = [];
  for (const block of parts) {
    let id: string | null = null;
    let event: string | null = null;
    const dataLines: string[] = [];
    for (const line of block.split('\n')) {
      if (line === '' || line.startsWith(':')) continue;
      const idx = line.indexOf(':');
      const field = idx === -1 ? line : line.slice(0, idx);
      let value = idx === -1 ? '' : line.slice(idx + 1);
      if (value.startsWith(' ')) value = value.slice(1);
      if (field === 'id') id = value;
      else if (field === 'event') event = value;
      else if (field === 'data') dataLines.push(value);
    }
    if (dataLines.length > 0) frames.push({ id, event, data: dataLines.join('\n') });
  }
  return { frames, rest };
}

export interface StreamOptions {
  after?: number;
  signal: AbortSignal;
  onEvent: (event: RunEvent) => void;
  onReconnect?: (attempt: number) => void;
  maxReconnects?: number;
  reconnectDelayMs?: number;
}

/**
 * Streams run events with fetch + ReadableStream. EventSource cannot send the
 * Authorization header, so this reads the SSE body manually. Reconnects with
 * ?after=<last seq> until a terminal event arrives or the caller aborts.
 * Resolves with the last terminal status seen, or null if it gave up.
 */
export async function streamRunEvents(runId: string, opts: StreamOptions): Promise<string | null> {
  let lastSeq = opts.after ?? 0;
  let attempts = 0;
  const maxReconnects = opts.maxReconnects ?? 8;
  const delay = opts.reconnectDelayMs ?? 1000;

  while (!opts.signal.aborted) {
    let terminal: string | null = null;
    try {
      const token = getToken();
      const headers: Record<string, string> = { Accept: 'text/event-stream' };
      if (token) headers.Authorization = `Bearer ${token}`;
      const url = buildUrl(`/v1/runs/${encodeURIComponent(runId)}/events/stream`, { after: lastSeq });
      const res = await fetch(url, { headers, signal: opts.signal, cache: 'no-store' });
      if (!res.ok || !res.body) {
        const text = await res.text();
        throw parseErrorBody(res.status, safeJson(text), res.headers.get('X-Trace-Id'));
      }
      attempts = 0;
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const parsed = parseSSEBuffer(buffer);
        buffer = parsed.rest;
        for (const frame of parsed.frames) {
          const event = safeJson(frame.data) as RunEvent;
          if (typeof event !== 'object' || event === null) continue;
          if (typeof event.seq === 'number') lastSeq = Math.max(lastSeq, event.seq);
          opts.onEvent(event);
          if ((TERMINAL_EVENTS as readonly string[]).includes(event.event_type)) {
            terminal = event.event_type;
          }
        }
      }
    } catch (err) {
      if (opts.signal.aborted) return null;
      if (err instanceof ApiError && err.status < 500 && err.status !== 429) throw err;
    }
    if (terminal) return terminal;
    if (opts.signal.aborted) return null;
    attempts += 1;
    if (attempts > maxReconnects) return null;
    opts.onReconnect?.(attempts);
    await new Promise((resolve) => setTimeout(resolve, delay));
  }
  return null;
}

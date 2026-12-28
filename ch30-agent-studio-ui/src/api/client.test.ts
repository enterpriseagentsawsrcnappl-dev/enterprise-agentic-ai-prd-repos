import { describe, expect, it } from 'vitest';
import { ApiError, buildUrl, formatApiError, isForbidden, newUuid, parseErrorBody } from './client';
import { parseSSEBuffer } from './sse';

describe('buildUrl', () => {
  it('drops empty query values and encodes the rest', () => {
    expect(buildUrl('/v1/runs', { limit: 25, status: undefined, cursor: '' })).toBe('/v1/runs?limit=25');
    expect(buildUrl('/v1/search', { q: 'a b&c' })).toBe('/v1/search?q=a+b%26c');
  });

  it('returns the bare path when there is no query', () => {
    expect(buildUrl('/v1/agents')).toBe('/v1/agents');
  });
});

describe('formatApiError', () => {
  it('includes the code and trace id so an operator can correlate', () => {
    const err = new ApiError(403, { code: 'forbidden', message: 'Not allowed', trace_id: 'abc123' });
    expect(formatApiError(err)).toBe('Not allowed (forbidden) [trace_id: abc123]');
  });

  it('handles plain errors and unknown values', () => {
    expect(formatApiError(new Error('boom'))).toBe('boom');
    expect(formatApiError('nope')).toBe('Unexpected error');
  });
});

describe('parseErrorBody', () => {
  it('reads the error envelope, including its trace id', () => {
    const env = parseErrorBody(500, { code: 'internal', message: 'Oops', trace_id: 'body-1', details: null }, 'hdr-9');
    expect(env.status).toBe(500);
    expect(env.code).toBe('internal');
    expect(env.traceId).toBe('body-1');
  });

  it('falls back to the header trace id when the envelope has none', () => {
    const env = parseErrorBody(404, { message: 'Missing' }, 'hdr-8');
    expect(env.message).toBe('Missing');
    expect(env.traceId).toBe('hdr-8');
  });

  it('uses the header trace id for a non-JSON body', () => {
    const err = parseErrorBody(502, 'Bad gateway HTML', 'hdr-7');
    expect(err.message).toBe('Request failed with status 502');
    expect(err.traceId).toBe('hdr-7');
  });

  it('detects 403 responses', () => {
    expect(isForbidden(new ApiError(403, { message: 'x' }))).toBe(true);
    expect(isForbidden(new ApiError(404, { message: 'x' }))).toBe(false);
  });
});

describe('newUuid', () => {
  it('returns a version 4 style UUID', () => {
    expect(newUuid()).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
  });
});

describe('parseSSEBuffer', () => {
  it('parses id, event and data fields from complete frames', () => {
    const raw = 'id: 1\nevent: run.queued\ndata: {"seq":1}\n\nid: 2\nevent: run.started\ndata: {"seq":2}\n\n';
    const { frames, rest } = parseSSEBuffer(raw);
    expect(rest).toBe('');
    expect(frames).toEqual([
      { id: '1', event: 'run.queued', data: '{"seq":1}' },
      { id: '2', event: 'run.started', data: '{"seq":2}' },
    ]);
  });

  it('keeps an incomplete trailing frame for the next chunk', () => {
    const { frames, rest } = parseSSEBuffer('id: 1\nevent: run.queued\ndata: {"seq"');
    expect(frames).toEqual([]);
    expect(rest).toContain('data: {"seq"');
  });

  it('ignores comment lines and joins multi-line data', () => {
    const { frames } = parseSSEBuffer(': keep-alive\n\nevent: x\ndata: line one\ndata: line two\n\n');
    expect(frames).toEqual([{ id: null, event: 'x', data: 'line one\nline two' }]);
  });

  it('handles CRLF line endings', () => {
    const { frames } = parseSSEBuffer('id: 5\r\nevent: run.succeeded\r\ndata: {}\r\n\r\n');
    expect(frames[0]).toEqual({ id: '5', event: 'run.succeeded', data: '{}' });
  });
});

import { describe, expect, it, vi } from 'vitest';
import { ApiError, api, apiBlob, clearToken, getToken, isForbidden, safeJson, setToken, UNAUTHORIZED_EVENT } from './client';
import { mockFetch, reply } from '../test/fetchMock';

describe('token storage', () => {
  it('stores, reads and clears the bearer token in sessionStorage', () => {
    expect(getToken()).toBeNull();
    setToken('abc');
    expect(getToken()).toBe('abc');
    clearToken();
    expect(getToken()).toBeNull();
  });

  it('returns null instead of throwing when storage is unavailable', () => {
    const spy = vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('blocked');
    });
    expect(getToken()).toBeNull();
    spy.mockRestore();
  });
});

describe('safeJson', () => {
  it('parses JSON and passes other text through unchanged', () => {
    expect(safeJson('{"a":1}')).toEqual({ a: 1 });
    expect(safeJson('<html>')).toBe('<html>');
  });
});

describe('api', () => {
  it('sends the bearer token and JSON accept header, and returns the parsed body', async () => {
    setToken('tok-1');
    const http = mockFetch([['GET', '/v1/agents', reply({ items: [], next_cursor: null })]]);
    const body = await api<{ items: unknown[] }>('/v1/agents', { query: { limit: 5, cursor: '' } });
    expect(body).toEqual({ items: [], next_cursor: null });
    const [call] = http.to('GET', '/v1/agents');
    expect(call.query.get('limit')).toBe('5');
    expect(call.query.has('cursor')).toBe(false);
    expect(call.headers.authorization).toBe('Bearer tok-1');
    expect(call.headers.accept).toBe('application/json');
    expect(call.headers['content-type']).toBeUndefined();
  });

  it('sends a JSON body with POST by default and the content type set', async () => {
    const http = mockFetch([['POST', '/v1/things', reply({ id: 'x' }, 201)]]);
    await api('/v1/things', { body: { name: 'n' } });
    const [call] = http.to('POST', '/v1/things');
    expect(call.body).toEqual({ name: 'n' });
    expect(call.headers['content-type']).toBe('application/json');
  });

  it('uses the requested method when one is given', async () => {
    const http = mockFetch([['PATCH', '/v1/agents/a1', reply({ id: 'a1' })]]);
    await api('/v1/agents/a1', { method: 'PATCH', body: { description: 'd' } });
    expect(http.to('PATCH', '/v1/agents/a1')).toHaveLength(1);
  });

  it('omits the token when auth is disabled for the call', async () => {
    setToken('tok-2');
    const http = mockFetch([['GET', '/health', reply({ ok: true })]]);
    await api('/health', { auth: false });
    expect(http.to('GET', '/health')[0].headers.authorization).toBeUndefined();
  });

  it('sends multipart form data without a JSON content type', async () => {
    const http = mockFetch([['POST', '/v1/knowledge/collections/c1/documents', reply({ id: 'd1' }, 201)]]);
    const form = new FormData();
    form.append('file', new Blob(['hello'], { type: 'text/plain' }), 'notes.txt');
    await api('/v1/knowledge/collections/c1/documents', { form });
    const [call] = http.to('POST', '/v1/knowledge/collections/c1/documents');
    expect(call.body).toBeInstanceOf(FormData);
    expect(call.headers['content-type']).toBeUndefined();
  });

  it('returns undefined-safe null for an empty success body', async () => {
    mockFetch([['DELETE', '/v1/things/1', reply(null, 204)]]);
    await expect(api('/v1/things/1', { method: 'DELETE' })).resolves.toBeNull();
  });

  it('throws an ApiError built from the error envelope, with the trace id', async () => {
    mockFetch([
      ['GET', '/v1/agents/x', reply({ code: 'not_found', message: 'No such agent', trace_id: 'tr-body', details: null }, 404)],
    ]);
    const err = await api('/v1/agents/x').then(
      () => null,
      (e: unknown) => e,
    );
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).status).toBe(404);
    expect((err as ApiError).code).toBe('not_found');
    expect((err as ApiError).traceId).toBe('tr-body');
  });

  it('falls back to the X-Trace-Id header when a plain-text error has no envelope', async () => {
    mockFetch([['GET', '/v1/broken', reply('gateway html', 502, { 'X-Trace-Id': 'hdr-502', 'content-type': 'text/html' })]]);
    await expect(api('/v1/broken')).rejects.toMatchObject({ status: 502, traceId: 'hdr-502' });
  });

  it('dispatches the unauthorized event on 401 so the session can be cleared', async () => {
    setToken('expired');
    mockFetch([['GET', '/v1/runs', reply({ code: 'unauthorized', message: 'Token expired', trace_id: 't' }, 401)]]);
    const listener = vi.fn();
    window.addEventListener(UNAUTHORIZED_EVENT, listener);
    await expect(api('/v1/runs')).rejects.toBeInstanceOf(ApiError);
    window.removeEventListener(UNAUTHORIZED_EVENT, listener);
    expect(listener).toHaveBeenCalledTimes(1);
  });

  it('does not treat a 401 from a login attempt as an expired session', async () => {
    mockFetch([['POST', '/v1/auth/login', reply({ code: 'bad', message: 'wrong', trace_id: 't' }, 401)]]);
    const listener = vi.fn();
    window.addEventListener(UNAUTHORIZED_EVENT, listener);
    await expect(api('/v1/auth/login', { method: 'POST', auth: false })).rejects.toBeInstanceOf(ApiError);
    window.removeEventListener(UNAUTHORIZED_EVENT, listener);
    expect(listener).not.toHaveBeenCalled();
  });

  it('marks 403 errors as forbidden', async () => {
    mockFetch([['GET', '/v1/policies', reply({ code: 'forbidden', message: 'no', trace_id: 't' }, 403)]]);
    const err: unknown = await api('/v1/policies').catch((e: unknown) => e);
    expect(isForbidden(err)).toBe(true);
  });
});

describe('apiBlob', () => {
  it('returns the response as a Blob for downloads', async () => {
    setToken('tok-blob');
    const http = mockFetch([['GET', '/v1/governance/audit/export', reply('id,action\n1,publish', 200, { 'content-type': 'text/csv' })]]);
    const blob = await apiBlob('/v1/governance/audit/export', { limit: 10 });
    expect(await blob.text()).toBe('id,action\n1,publish');
    const [call] = http.to('GET', '/v1/governance/audit/export');
    expect(call.query.get('limit')).toBe('10');
    expect(call.headers.authorization).toBe('Bearer tok-blob');
  });

  it('throws an ApiError for a failed download', async () => {
    mockFetch([['GET', '/v1/governance/audit/export', reply({ code: 'forbidden', message: 'Nope', trace_id: 'tr-x' }, 403)]]);
    await expect(apiBlob('/v1/governance/audit/export')).rejects.toMatchObject({ status: 403, code: 'forbidden', traceId: 'tr-x' });
  });
});

describe('newUuid', () => {
  it('uses crypto.randomUUID when the browser provides it', async () => {
    const { newUuid } = await import('./client');
    vi.stubGlobal('crypto', { randomUUID: () => 'fixed-uuid' });
    expect(newUuid()).toBe('fixed-uuid');
    vi.unstubAllGlobals();
  });

  it('builds a v4 UUID from random bytes on insecure origins without randomUUID', async () => {
    const { newUuid } = await import('./client');
    vi.stubGlobal('crypto', { getRandomValues: (bytes: Uint8Array) => bytes.fill(0xff) });
    const id = newUuid();
    expect(id).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
    expect(id).toBe('ffffffff-ffff-4fff-bfff-ffffffffffff');
    vi.unstubAllGlobals();
  });

  it('falls back to Math.random when no crypto API exists at all', async () => {
    const { newUuid } = await import('./client');
    vi.stubGlobal('crypto', undefined);
    expect(newUuid()).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
    vi.unstubAllGlobals();
  });
});

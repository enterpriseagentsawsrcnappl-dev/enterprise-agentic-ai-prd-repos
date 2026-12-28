// A fetch stub that answers only the routes a test declares. Anything else gets a
// 404 and is recorded, and the global afterEach in setup.ts fails the test.
// The real network is never reached.
import { vi } from 'vitest';

export interface Call {
  method: string;
  path: string;
  query: URLSearchParams;
  body: unknown;
  headers: Record<string, string>;
}

/** A reply with an explicit status and headers. Plain values are sent as 200 JSON. */
export interface Reply {
  __reply: true;
  status: number;
  body: unknown;
  headers: Record<string, string>;
}

export function reply(body: unknown, status = 200, headers: Record<string, string> = {}): Reply {
  return { __reply: true, status, body, headers };
}

/** A function gets the call; anything else is the reply itself. */
export type Responder = ((call: Call) => unknown) | Reply | Response | string | null | unknown[] | Record<string, unknown>;
/** [method, path pattern, responder]. Pattern segments like :id match one path segment. */
export type Route = [method: string, pattern: string, responder: Responder];
export type Routes = Route[];

interface Compiled {
  method: string;
  re: RegExp;
  responder: Responder;
}

let unmatched: Call[] = [];

/** Returns and clears the calls that no route answered. */
export function takeUnmatched(): Call[] {
  const out = unmatched;
  unmatched = [];
  return out;
}

function compile(pattern: string): RegExp {
  const escaped = pattern.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/:[A-Za-z_]+/g, '[^/]+');
  return new RegExp(`^${escaped}$`);
}

function toHeaderObject(init?: HeadersInit): Record<string, string> {
  const out: Record<string, string> = {};
  if (!init) return out;
  new Headers(init).forEach((value, key) => {
    out[key] = value;
  });
  return out;
}

async function toBody(init: RequestInit | undefined): Promise<unknown> {
  const raw = init?.body;
  if (raw === undefined || raw === null) return undefined;
  if (typeof raw === 'string') {
    try {
      return JSON.parse(raw) as unknown;
    } catch {
      return raw;
    }
  }
  return raw;
}

function toResponse(value: unknown): Response {
  if (value instanceof Response) return value;
  const r = value !== null && typeof value === 'object' && (value as Reply).__reply === true ? (value as Reply) : null;
  const status = r ? r.status : 200;
  const body = r ? r.body : value;
  if (typeof body === 'string') {
    // Text bodies are sent as they are, like a proxy error page or a CSV export.
    const headers: Record<string, string> = { 'content-type': 'text/plain', ...(r?.headers ?? {}) };
    return new Response(body, { status, headers });
  }
  const headers: Record<string, string> = { 'content-type': 'application/json', ...(r?.headers ?? {}) };
  if (status === 204) return new Response(null, { status, headers });
  return new Response(body === undefined ? null : JSON.stringify(body), { status, headers });
}

/** Stubs global fetch for the current test. Returns the recorded calls and the fetch spy. */
export function mockFetch(routes: Routes = []) {
  const calls: Call[] = [];
  const compiled: Compiled[] = routes.map(([method, pattern, responder]) => ({
    method: method.toUpperCase(),
    re: compile(pattern),
    responder,
  }));

  const spy = vi.fn(async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const raw = typeof input === 'string' ? input : input instanceof URL ? input.toString() : input.url;
    const url = new URL(raw, 'http://studio.test');
    const method = (init?.method ?? 'GET').toUpperCase();
    const call: Call = {
      method,
      path: url.pathname,
      query: url.searchParams,
      body: await toBody(init),
      headers: toHeaderObject(init?.headers),
    };
    calls.push(call);
    const hit = compiled.find((r) => r.method === method && r.re.test(url.pathname));
    if (!hit) {
      unmatched.push(call);
      return toResponse(reply({ code: 'not_mocked', message: `No mock for ${method} ${url.pathname}`, trace_id: 'none' }, 404));
    }
    const value = typeof hit.responder === 'function' ? (hit.responder as (c: Call) => unknown)(call) : hit.responder;
    return toResponse(await value);
  });

  vi.stubGlobal('fetch', spy);
  return {
    calls,
    spy,
    /** Calls made to one method and path, in order. */
    to(method: string, path: string): Call[] {
      return calls.filter((c) => c.method === method.toUpperCase() && c.path === path);
    },
  };
}

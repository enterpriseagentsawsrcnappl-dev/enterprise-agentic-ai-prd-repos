import type { ErrorEnvelope } from './types';

// Only the bearer token is kept in the browser (sessionStorage). Provider keys
// and other secrets never reach the UI.
export const TOKEN_KEY = 'agent-studio.token';
export const USER_KEY = 'agent-studio.user';
export const UNAUTHORIZED_EVENT = 'agent-studio:unauthorized';

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly traceId: string | null;
  readonly details: Record<string, unknown> | null;

  constructor(status: number, envelope: Partial<ErrorEnvelope> & { message?: string }) {
    super(envelope.message ?? `Request failed with status ${status}`);
    this.name = 'ApiError';
    this.status = status;
    this.code = envelope.code ?? `http_${status}`;
    this.traceId = envelope.trace_id ?? null;
    this.details = envelope.details ?? null;
  }
}

export function getToken(): string | null {
  try {
    return sessionStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string): void {
  sessionStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  sessionStorage.removeItem(TOKEN_KEY);
  sessionStorage.removeItem(USER_KEY);
}

/** Builds a same-origin relative URL with defined query params only. */
export function buildUrl(path: string, query?: Record<string, string | number | boolean | null | undefined>): string {
  if (!query) return path;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === '') continue;
    params.append(key, String(value));
  }
  const qs = params.toString();
  return qs ? `${path}?${qs}` : path;
}

/** Turns any thrown value into a line an operator can paste into a ticket. */
export function formatApiError(err: unknown): string {
  if (err instanceof ApiError) {
    const trace = err.traceId ? ` [trace_id: ${err.traceId}]` : '';
    return `${err.message} (${err.code})${trace}`;
  }
  if (err instanceof Error) return err.message;
  return 'Unexpected error';
}

/** Parses an error response body. Falls back gracefully for non-JSON bodies. */
export function parseErrorBody(status: number, body: unknown, headerTraceId: string | null): ApiError {
  if (body && typeof body === 'object' && 'message' in body) {
    const env = body as Partial<ErrorEnvelope>;
    return new ApiError(status, { ...env, trace_id: env.trace_id ?? headerTraceId ?? undefined });
  }
  return new ApiError(status, { message: `Request failed with status ${status}`, trace_id: headerTraceId ?? undefined });
}

export function isForbidden(err: unknown): boolean {
  return err instanceof ApiError && err.status === 403;
}

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  body?: unknown;
  query?: Record<string, string | number | boolean | null | undefined>;
  headers?: Record<string, string>;
  signal?: AbortSignal;
  /** Multipart body; the browser sets the boundary, so no Content-Type is sent. */
  form?: FormData;
  auth?: boolean;
}

export async function api<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const res = await rawRequest(path, opts);
  const text = await res.text();
  const body: unknown = text ? safeJson(text) : null;
  if (!res.ok) {
    const err = parseErrorBody(res.status, body, res.headers.get('X-Trace-Id'));
    if (res.status === 401 && opts.auth !== false) {
      window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT));
    }
    throw err;
  }
  return body as T;
}

/** Fetches a non-JSON resource (CSV export, JSON download) with the bearer token. */
export async function apiBlob(path: string, query?: RequestOptions['query']): Promise<Blob> {
  const res = await rawRequest(path, { query });
  if (!res.ok) {
    const text = await res.text();
    throw parseErrorBody(res.status, safeJson(text), res.headers.get('X-Trace-Id'));
  }
  return res.blob();
}

export function safeJson(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

async function rawRequest(path: string, opts: RequestOptions): Promise<Response> {
  const headers: Record<string, string> = { Accept: 'application/json', ...opts.headers };
  const token = getToken();
  if (token && opts.auth !== false) headers.Authorization = `Bearer ${token}`;
  let body: BodyInit | undefined;
  if (opts.form) {
    body = opts.form;
  } else if (opts.body !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(opts.body);
  }
  return fetch(buildUrl(path, opts.query), {
    method: opts.method ?? (body ? 'POST' : 'GET'),
    headers,
    body,
    signal: opts.signal,
    credentials: 'same-origin',
  });
}

export function newUuid(): string {
  const c = globalThis.crypto as Crypto | undefined;
  if (c && typeof c.randomUUID === 'function') return c.randomUUID();
  // Fallback for non-secure origins where randomUUID is unavailable.
  const bytes = new Uint8Array(16);
  if (c && typeof c.getRandomValues === 'function') c.getRandomValues(bytes);
  else for (let i = 0; i < 16; i++) bytes[i] = Math.floor(Math.random() * 256);
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

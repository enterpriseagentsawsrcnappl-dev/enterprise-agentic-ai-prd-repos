import type { Page, RunEvent, RunEventType, User } from '../api/types';

// ---------- Paging ----------

/** Appends a page to the items already loaded. Keeps the newest cursor. */
export function mergePage<T>(prev: T[], page: Page<T>, keyOf: (item: T) => string): T[] {
  const seen = new Set(prev.map(keyOf));
  const merged = [...prev];
  for (const item of page.items) {
    const key = keyOf(item);
    if (!seen.has(key)) {
      seen.add(key);
      merged.push(item);
    }
  }
  return merged;
}

/** Returns the query params for the next page, or null when the list is exhausted. */
export function nextPageParams(
  nextCursor: string | null,
  limit = 25,
): { limit: number; cursor: string } | null {
  if (!nextCursor) return null;
  return { limit, cursor: nextCursor };
}

// ---------- Quiz ----------

export interface QuizQuestionLike {
  id: string;
  answer: number;
}

export interface QuizScore {
  correct: number;
  total: number;
  percent: number;
  answered: number;
  complete: boolean;
}

/** Scores answers given as { questionId: selectedOptionIndex }. */
export function scoreQuiz(questions: QuizQuestionLike[], answers: Record<string, number>): QuizScore {
  const total = questions.length;
  let correct = 0;
  let answered = 0;
  for (const q of questions) {
    const picked = answers[q.id];
    if (picked === undefined) continue;
    answered += 1;
    if (picked === q.answer) correct += 1;
  }
  const percent = total === 0 ? 0 : Math.round((correct / total) * 100);
  return { correct, total, percent, answered, complete: total > 0 && answered === total };
}

// ---------- JSON editing ----------

export type JsonCheck =
  | { ok: true; value: Record<string, unknown> }
  | { ok: false; error: string };

/** Validates that text is a JSON object (not an array or primitive). */
export function validateJsonObject(text: string): JsonCheck {
  if (text.trim() === '') return { ok: false, error: 'Configuration is empty. Use {} for no settings.' };
  try {
    const value: unknown = JSON.parse(text);
    if (value === null || typeof value !== 'object' || Array.isArray(value)) {
      return { ok: false, error: 'Configuration must be a JSON object.' };
    }
    return { ok: true, value: value as Record<string, unknown> };
  } catch (err) {
    return { ok: false, error: `Invalid JSON: ${err instanceof Error ? err.message : 'parse error'}` };
  }
}

// ---------- Run events ----------

export type EventKind = 'agent' | 'memory' | 'knowledge' | 'model' | 'policy' | 'tool' | 'approval' | 'terminal';

export function eventKind(eventType: RunEventType | string): EventKind {
  if (eventType.startsWith('run.succeeded') || eventType.startsWith('run.failed') || eventType.startsWith('run.cancelled')) {
    return 'terminal';
  }
  if (eventType === 'run.waiting_approval') return 'approval';
  if (eventType.startsWith('run.')) return 'agent';
  if (eventType.startsWith('memory.')) return 'memory';
  if (eventType.startsWith('knowledge.')) return 'knowledge';
  if (eventType.startsWith('model.')) return 'model';
  if (eventType.startsWith('policy.')) return 'policy';
  if (eventType.startsWith('tool.')) return 'tool';
  if (eventType.startsWith('approval.')) return 'approval';
  return 'agent';
}

/** One short human-readable line describing an event's payload. */
export function summarizeEvent(event: Pick<RunEvent, 'event_type' | 'data'>): string {
  const d = event.data ?? {};
  const str = (key: string): string | null => (typeof d[key] === 'string' ? (d[key] as string) : null);
  const num = (key: string): number | null => (typeof d[key] === 'number' ? (d[key] as number) : null);
  switch (event.event_type) {
    case 'tool.call.requested':
    case 'tool.call.completed':
      return `${str('tool_name') ?? str('tool') ?? 'tool'}${str('status') ? ` - ${str('status')}` : ''}`;
    case 'policy.decision':
      return `${str('decision') ?? 'decision'}${str('reason') ? `: ${str('reason')}` : ''}`;
    case 'knowledge.retrieved':
      return `${num('hits') ?? 0} chunk(s) retrieved`;
    case 'memory.recalled':
      return `${num('records') ?? 0} memory record(s) recalled`;
    case 'model.call.completed':
      return `${str('model') ?? 'model'} call completed${num('latency_ms') !== null ? ` in ${num('latency_ms')} ms` : ''}`;
    case 'approval.requested':
      return `approval requested for ${str('tool_name') ?? 'tool'}`;
    case 'approval.decided':
      return `approval ${str('decision') ?? 'decided'}`;
    case 'run.failed':
      return `failed${str('error_code') ? `: ${str('error_code')}` : ''}`;
    default:
      return event.event_type.replace(/\./g, ' ');
  }
}

// ---------- Formatting ----------

export function formatPercent(ratio: number): string {
  return `${(ratio * 100).toFixed(1)}%`;
}

export function formatMs(ms: number): string {
  if (ms >= 1000) return `${(ms / 1000).toFixed(2)} s`;
  return `${Math.round(ms)} ms`;
}

export function formatUsd(value: number): string {
  return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 4 }).format(value);
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const units = ['KB', 'MB', 'GB', 'TB'];
  let value = bytes / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toFixed(value >= 10 ? 0 : 1)} ${units[unit]}`;
}

export function formatCitation(file: string, page: number | null): string {
  return page === null ? file : `${file}#${page}`;
}

// ---------- Permissions ----------

export function hasPermission(user: Pick<User, 'permissions'> | null | undefined, permission: string): boolean {
  return !!user && user.permissions.includes(permission);
}

export function hasAnyPermission(user: Pick<User, 'permissions'> | null | undefined, permissions: string[]): boolean {
  return permissions.some((p) => hasPermission(user, p));
}

/** Percentage (0-100) of used against limit, clamped. Zero limit means 0. */
export function usagePercent(used: number, limit: number): number {
  if (!limit || limit <= 0) return 0;
  return Math.min(100, Math.max(0, (used / limit) * 100));
}

import { describe, expect, it } from 'vitest';
import {
  eventKind,
  formatBytes,
  formatCitation,
  hasPermission,
  mergePage,
  nextPageParams,
  scoreQuiz,
  summarizeEvent,
  usagePercent,
  validateJsonObject,
} from './helpers';

describe('scoreQuiz', () => {
  const questions = [
    { id: 'a', answer: 0 },
    { id: 'b', answer: 2 },
    { id: 'c', answer: 3 },
  ];

  it('counts only correct answers and reports the percentage', () => {
    const score = scoreQuiz(questions, { a: 0, b: 1, c: 3 });
    expect(score.correct).toBe(2);
    expect(score.total).toBe(3);
    expect(score.percent).toBe(67);
    expect(score.answered).toBe(3);
    expect(score.complete).toBe(true);
  });

  it('is not complete until every question is answered', () => {
    const score = scoreQuiz(questions, { a: 0 });
    expect(score.answered).toBe(1);
    expect(score.complete).toBe(false);
    expect(score.correct).toBe(1);
  });

  it('returns zero for an empty set without dividing by zero', () => {
    const score = scoreQuiz([], {});
    expect(score.percent).toBe(0);
    expect(score.complete).toBe(false);
  });
});

describe('mergePage and nextPageParams (cursor paging)', () => {
  it('appends new items and skips duplicates by key', () => {
    const first = mergePage([], { items: [{ id: '1' }, { id: '2' }], next_cursor: 'c2' }, (i) => i.id);
    const merged = mergePage(first, { items: [{ id: '2' }, { id: '3' }], next_cursor: null }, (i) => i.id);
    expect(merged.map((i) => i.id)).toEqual(['1', '2', '3']);
  });

  it('builds the next page params from an opaque cursor', () => {
    expect(nextPageParams('abc', 10)).toEqual({ limit: 10, cursor: 'abc' });
  });

  it('returns null when the list is exhausted', () => {
    expect(nextPageParams(null)).toBeNull();
  });
});

describe('validateJsonObject', () => {
  it('accepts a JSON object', () => {
    const result = validateJsonObject('{"max_steps": 8}');
    expect(result.ok).toBe(true);
  });

  it('rejects invalid JSON with a message', () => {
    const result = validateJsonObject('{"max_steps": 8');
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toMatch(/Invalid JSON/);
  });

  it('rejects arrays and primitives', () => {
    expect(validateJsonObject('[1,2]').ok).toBe(false);
    expect(validateJsonObject('42').ok).toBe(false);
    expect(validateJsonObject('null').ok).toBe(false);
  });

  it('rejects empty text', () => {
    expect(validateJsonObject('   ').ok).toBe(false);
  });
});

describe('run event helpers', () => {
  it('maps event types to timeline colour kinds', () => {
    expect(eventKind('memory.recalled')).toBe('memory');
    expect(eventKind('knowledge.retrieved')).toBe('knowledge');
    expect(eventKind('model.call.completed')).toBe('model');
    expect(eventKind('policy.decision')).toBe('policy');
    expect(eventKind('tool.call.requested')).toBe('tool');
    expect(eventKind('approval.requested')).toBe('approval');
    expect(eventKind('run.waiting_approval')).toBe('approval');
    expect(eventKind('run.started')).toBe('agent');
    expect(eventKind('run.succeeded')).toBe('terminal');
    expect(eventKind('run.cancelled')).toBe('terminal');
  });

  it('summarises a policy decision with its reason', () => {
    expect(summarizeEvent({ event_type: 'policy.decision', data: { decision: 'deny', reason: 'financial needs approval' } })).toBe(
      'deny: financial needs approval',
    );
  });

  it('falls back to a readable event name', () => {
    expect(summarizeEvent({ event_type: 'run.queued', data: {} })).toBe('run queued');
  });
});

describe('formatting and permissions', () => {
  it('formats citations as file#page, or file alone without a page', () => {
    expect(formatCitation('policy.pdf', 4)).toBe('policy.pdf#4');
    expect(formatCitation('notes.md', null)).toBe('notes.md');
  });

  it('formats byte sizes', () => {
    expect(formatBytes(512)).toBe('512 B');
    expect(formatBytes(2048)).toBe('2.0 KB');
    expect(formatBytes(5 * 1024 * 1024)).toBe('5.0 MB');
  });

  it('clamps usage percentages between 0 and 100', () => {
    expect(usagePercent(50, 200)).toBe(25);
    expect(usagePercent(500, 200)).toBe(100);
    expect(usagePercent(5, 0)).toBe(0);
  });

  it('checks permission strings on the user', () => {
    const user = { permissions: ['runs:read', 'agents:read'] };
    expect(hasPermission(user, 'runs:read')).toBe(true);
    expect(hasPermission(user, 'tenants:manage')).toBe(false);
    expect(hasPermission(null, 'runs:read')).toBe(false);
  });
});

import { describe, expect, it } from 'vitest';
import { QUIZ_SETS, TOTAL_QUIZ_QUESTIONS } from './quizzes';
import { scoreQuiz } from '../lib/helpers';

describe('quiz content', () => {
  it('has the eight required sets', () => {
    expect(QUIZ_SETS).toHaveLength(8);
    expect(QUIZ_SETS.map((s) => s.id)).toEqual([
      'architecture',
      'agents',
      'mcp',
      'knowledge',
      'security',
      'memory',
      'observability',
      'azure-compose',
    ]);
  });

  it.each(QUIZ_SETS.map((s) => [s.title, s] as const))('%s has at least 7 questions', (_title, set) => {
    expect(set.questions.length).toBeGreaterThanOrEqual(7);
  });

  it('has at least 56 questions in total', () => {
    expect(TOTAL_QUIZ_QUESTIONS).toBeGreaterThanOrEqual(56);
  });

  it('gives every question four options, one valid answer index and an explanation', () => {
    for (const set of QUIZ_SETS) {
      for (const q of set.questions) {
        expect(q.options, q.id).toHaveLength(4);
        expect(q.answer, q.id).toBeGreaterThanOrEqual(0);
        expect(q.answer, q.id).toBeLessThanOrEqual(3);
        expect(q.explanation.length, q.id).toBeGreaterThan(10);
      }
    }
  });

  it('has unique question ids across all sets', () => {
    const ids = QUIZ_SETS.flatMap((s) => s.questions.map((q) => q.id));
    expect(new Set(ids).size).toBe(ids.length);
  });

  it('scores a perfect run of one set to 100 percent', () => {
    const set = QUIZ_SETS[0];
    const answers = Object.fromEntries(set.questions.map((q) => [q.id, q.answer]));
    const score = scoreQuiz(set.questions, answers);
    expect(score.percent).toBe(100);
    expect(score.complete).toBe(true);
  });
});

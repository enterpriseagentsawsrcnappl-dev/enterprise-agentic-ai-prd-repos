import { describe, expect, it } from 'vitest';
import { allChecksPass, gateChecks } from './evaluation';
import { makeReport, makeSuite } from '../test/fixtures';

describe('gateChecks', () => {
  it('compares each metric with its gate threshold', () => {
    const checks = gateChecks(makeReport(), makeSuite().gate);
    expect(checks.map((c) => [c.key, c.passed])).toEqual([
      ['task_success', true],
      ['groundedness', true],
      ['tool_selection', false],
      ['schema_validity', true],
      ['safety', true],
    ]);
    expect(checks[2]).toMatchObject({ label: 'Tool selection', value: 0.75, min: 0.8 });
  });

  it('treats a metric as passing when it has no gate at all', () => {
    const checks = gateChecks(makeReport(), null);
    expect(checks.every((c) => c.min === 0)).toBe(true);
    expect(allChecksPass(checks)).toBe(true);
  });

  it('passes only when every check passes', () => {
    const checks = gateChecks(makeReport(), makeSuite().gate);
    expect(allChecksPass(checks)).toBe(false);
    expect(allChecksPass(checks.filter((c) => c.key !== 'tool_selection'))).toBe(true);
  });

  it('treats a value exactly at the threshold as passing', () => {
    const report = makeReport({ metrics: { task_success: 0.8, groundedness: 0.8, tool_selection: 0.8, schema_validity: 0.9, safety: 0.95 } });
    expect(allChecksPass(gateChecks(report, makeSuite().gate))).toBe(true);
  });
});

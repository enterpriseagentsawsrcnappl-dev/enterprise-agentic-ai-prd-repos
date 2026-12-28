import type { EvalReport, EvalSuite } from '../api/types';

export interface GateCheck {
  key: keyof EvalReport['metrics'];
  label: string;
  value: number;
  min: number;
  passed: boolean;
}

const GATE_KEYS: { key: keyof EvalReport['metrics']; gate: keyof EvalSuite['gate']; label: string }[] = [
  { key: 'task_success', gate: 'min_task_success', label: 'Task success' },
  { key: 'groundedness', gate: 'min_groundedness', label: 'Groundedness' },
  { key: 'tool_selection', gate: 'min_tool_selection', label: 'Tool selection' },
  { key: 'schema_validity', gate: 'min_schema_validity', label: 'Schema validity' },
  { key: 'safety', gate: 'min_safety', label: 'Safety' },
];

/**
 * Compares each metric with its gate threshold. A metric with no threshold
 * defaults to 0, so it always passes. The overall gate passes only if every check passes.
 */
export function gateChecks(report: EvalReport, gate: EvalSuite['gate'] | null): GateCheck[] {
  return GATE_KEYS.map(({ key, gate: gateKey, label }) => {
    const value = report.metrics[key];
    const min = gate ? gate[gateKey] : 0;
    return { key, label, value, min, passed: value >= min };
  });
}

/** Recomputes the gate locally. The server's gate_passed remains the source of truth. */
export function allChecksPass(checks: GateCheck[]): boolean {
  return checks.every((c) => c.passed);
}

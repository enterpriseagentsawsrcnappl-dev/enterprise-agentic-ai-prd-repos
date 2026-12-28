import type { IngestionStep, IngestionStepName } from '../api/types';
import { formatMs } from '../lib/helpers';

export const PIPELINE_STEPS: IngestionStepName[] = ['scan', 'parse', 'normalize', 'classify', 'chunk', 'embed', 'index', 'publish'];

/**
 * Animated ingestion pipeline. Each step from the document's `steps` array becomes
 * a chip. Done steps glow, failed steps shake, unreached steps stay dim.
 */
export function IngestionSteps({ steps }: { steps: IngestionStep[] }) {
  const byName = new Map(steps.map((s) => [s.name, s]));
  const doneCount = steps.filter((s) => s.status === 'done' || s.status === 'skipped').length;
  const pct = Math.round((doneCount / PIPELINE_STEPS.length) * 100);
  return (
    <div className="pipeline" aria-label={`Ingestion pipeline, ${pct}% complete`}>
      <div className="pipeline-track" aria-hidden="true">
        <div className="pipeline-fill" style={{ width: `${pct}%` }} />
      </div>
      <ol className="pipeline-steps">
        {PIPELINE_STEPS.map((name, i) => {
          const step = byName.get(name);
          const status = step ? step.status : 'pending';
          return (
            <li
              key={name}
              className={`step-chip step-${status}`}
              style={{ animationDelay: `${i * 90}ms` }}
              title={step ? `${step.detail} (${formatMs(step.duration_ms)})` : 'not reached yet'}
            >
              <span className="step-index">{i + 1}</span>
              <span className="step-name">{name}</span>
              {step && <span className="step-ms">{formatMs(step.duration_ms)}</span>}
            </li>
          );
        })}
      </ol>
    </div>
  );
}

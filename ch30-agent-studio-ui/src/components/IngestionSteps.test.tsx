import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { IngestionSteps, PIPELINE_STEPS } from './IngestionSteps';
import { makeDocument } from '../test/fixtures';

describe('IngestionSteps', () => {
  it('lists every pipeline stage in order, even when none have run', () => {
    render(<IngestionSteps steps={[]} />);
    const names = screen.getAllByRole('listitem').map((li) => li.querySelector('.step-name')?.textContent);
    expect(names).toEqual(PIPELINE_STEPS);
    expect(screen.getByLabelText('Ingestion pipeline, 0% complete')).toBeTruthy();
  });

  it('marks completed, failed and not-yet-reached stages and reports progress', () => {
    const { container } = render(<IngestionSteps steps={makeDocument().steps} />);
    expect(container.querySelector('.step-done')?.textContent).toContain('scan');
    expect(container.querySelector('.step-failed')?.textContent).toContain('embed');
    expect(container.querySelectorAll('.step-pending')).toHaveLength(5);
    // scan and parse are done: 2 of 8 stages.
    expect(screen.getByLabelText('Ingestion pipeline, 25% complete')).toBeTruthy();
  });

  it('counts skipped stages as complete', () => {
    render(<IngestionSteps steps={[{ name: 'scan', status: 'skipped', detail: 'no change', duration_ms: 0 }]} />);
    expect(screen.getByLabelText('Ingestion pipeline, 13% complete')).toBeTruthy();
  });
});

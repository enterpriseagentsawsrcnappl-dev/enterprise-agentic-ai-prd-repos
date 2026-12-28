import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { ArchitectureFlow } from './ArchitectureFlow';

describe('ArchitectureFlow', () => {
  it('labels every component on the request path', () => {
    render(<ArchitectureFlow />);
    for (const label of ['Browser', 'React UI', 'FastAPI API', 'Agent Hub / Runtime', 'LLM Gateway', 'MCP Tool Registry', 'OPA Policy', 'PostgreSQL + pgvector']) {
      expect(screen.getByText(label)).toBeTruthy();
    }
  });

  it('draws one flow segment per hop and names the data flow in the caption', () => {
    const { container } = render(<ArchitectureFlow />);
    expect(container.querySelectorAll('.flow-line')).toHaveLength(7);
    expect(screen.getByRole('img', { name: /Architecture data flow/ })).toBeTruthy();
    expect(screen.getByText(/Request path: browser to React UI/)).toBeTruthy();
  });
});

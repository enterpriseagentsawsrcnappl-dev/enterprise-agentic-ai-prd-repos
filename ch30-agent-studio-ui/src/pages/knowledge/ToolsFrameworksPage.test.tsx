import { fireEvent, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { filterTools, ToolsFrameworksPage } from './ToolsFrameworksPage';
import { TOOLS, TOOL_CATEGORIES } from '../../content/tools';
import { renderWithProviders } from '../../test/render';

describe('filterTools', () => {
  it('returns all tools for the All category and an empty query', () => {
    expect(filterTools('', 'All')).toHaveLength(TOOLS.length);
  });

  it('filters by category and by free text across name, role and why', () => {
    const observability = filterTools('', 'Observability');
    expect(observability.length).toBeGreaterThan(0);
    expect(observability.every((t) => t.category === 'Observability')).toBe(true);
    expect(filterTools('fastapi', 'All').map((t) => t.name)).toContain('FastAPI');
    expect(filterTools('fastapi', 'Frontend').map((t) => t.name)).not.toContain('FastAPI');
  });
});

describe('ToolsFrameworksPage', () => {
  it('lists every technology with its version, role and reason for choosing it', () => {
    renderWithProviders(<ToolsFrameworksPage />);
    expect(screen.getByText(`${TOOLS.length} technologies used in this project, with the version, the role each plays and why it was chosen.`)).toBeTruthy();
    expect(screen.getByRole('heading', { name: 'FastAPI' })).toBeTruthy();
    expect(screen.getByText('version 0.115+')).toBeTruthy();
    expect(screen.getByText(`${TOOLS.length} shown`)).toBeTruthy();
  });

  it('marks the selected category chip with aria-pressed and filters the grid', () => {
    renderWithProviders(<ToolsFrameworksPage />);
    const chip = screen.getByRole('button', { name: 'Backend API' });
    fireEvent.click(chip);
    expect(chip.getAttribute('aria-pressed')).toBe('true');
    expect(screen.getByRole('button', { name: 'All' }).getAttribute('aria-pressed')).toBe('false');
    const expected = TOOLS.filter((t) => t.category === 'Backend API').length;
    expect(screen.getByText(`${expected} shown`)).toBeTruthy();
    expect(screen.queryByRole('heading', { name: 'Python' })).toBeNull();
  });

  it('shows every category chip plus All', () => {
    renderWithProviders(<ToolsFrameworksPage />);
    expect(screen.getAllByRole('button', { pressed: false })).toHaveLength(TOOL_CATEGORIES.length);
  });

  it('combines the search box with the category filter', () => {
    renderWithProviders(<ToolsFrameworksPage />);
    fireEvent.click(screen.getByRole('button', { name: 'Security and policy' }));
    fireEvent.change(screen.getByLabelText('Search tools'), { target: { value: 'zzz-no-match' } });
    expect(screen.getByText('0 shown')).toBeTruthy();
  });
});

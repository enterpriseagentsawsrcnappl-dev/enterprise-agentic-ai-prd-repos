import { fireEvent, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { filterGlossary, GlossaryPage, groupByLetter } from './GlossaryPage';
import { GLOSSARY } from '../../content/glossary';
import { renderWithProviders } from '../../test/render';

describe('filterGlossary', () => {
  const items = [
    { term: 'Agent', definition: 'A goal-directed program', where: 'Catalogue' },
    { term: 'Memory', definition: 'Stored context', where: 'Memory page' },
  ];

  it('returns every item for an empty or blank query', () => {
    expect(filterGlossary(items, '')).toHaveLength(2);
    expect(filterGlossary(items, '   ')).toHaveLength(2);
  });

  it('matches case-insensitively on term, definition or where-used text', () => {
    expect(filterGlossary(items, 'AGENT').map((i) => i.term)).toEqual(['Agent']);
    expect(filterGlossary(items, 'context').map((i) => i.term)).toEqual(['Memory']);
    expect(filterGlossary(items, 'catalogue').map((i) => i.term)).toEqual(['Agent']);
    expect(filterGlossary(items, 'nothing-matches')).toEqual([]);
  });
});

describe('groupByLetter', () => {
  it('sorts terms alphabetically and groups them under their first letter', () => {
    const groups = groupByLetter([
      { term: 'Tool' },
      { term: 'agent' },
      { term: 'Audit' },
    ]);
    expect(groups.map(([letter]) => letter)).toEqual(['A', 'T']);
    expect(groups[0][1].map((t) => t.term)).toEqual(['agent', 'Audit']);
  });
});

describe('GlossaryPage', () => {
  it('shows the full glossary count and the terms with where-used notes', () => {
    renderWithProviders(<GlossaryPage />);
    expect(screen.getByText(`${GLOSSARY.length} enterprise agentic AI terms in plain English, each with where it appears in this project.`)).toBeTruthy();
    expect(screen.getByText(`${GLOSSARY.length} term(s) shown`)).toBeTruthy();
    expect(screen.getByRole('region', { name: 'Terms starting with A' })).toBeTruthy();
    expect(screen.getAllByText('Where it appears here:').length).toBeGreaterThan(0);
  });

  it('narrows the list as the user types and reports the count', () => {
    renderWithProviders(<GlossaryPage />);
    fireEvent.change(screen.getByLabelText('Search terms'), { target: { value: 'idempotency' } });
    const shown = GLOSSARY.filter((t) => `${t.term} ${t.definition} ${t.where}`.toLowerCase().includes('idempotency')).length;
    expect(screen.getByText(`${shown} term(s) shown`)).toBeTruthy();
    expect(screen.getAllByText(/Idempotency/).length).toBeGreaterThan(0);
  });

  it('shows the empty state when no term matches', () => {
    renderWithProviders(<GlossaryPage />);
    fireEvent.change(screen.getByLabelText('Search terms'), { target: { value: 'zzqqxx' } });
    expect(screen.getByText('No matching terms')).toBeTruthy();
    expect(screen.getByText('0 term(s) shown')).toBeTruthy();
  });
});

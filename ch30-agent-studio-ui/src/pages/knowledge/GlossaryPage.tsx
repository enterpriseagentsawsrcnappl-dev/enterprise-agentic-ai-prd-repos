import { useMemo, useState } from 'react';
import { GLOSSARY } from '../../content/glossary';
import { Card, EmptyState, PageHeader } from '../../components/ui';
import { Icon } from '../../components/icons';

/** Filters terms by a case-insensitive match on term, definition or where-used text. */
export function filterGlossary<T extends { term: string; definition: string; where: string }>(items: T[], query: string): T[] {
  const q = query.trim().toLowerCase();
  if (!q) return items;
  return items.filter((t) => `${t.term} ${t.definition} ${t.where}`.toLowerCase().includes(q));
}

/** Groups already-sorted terms by their first letter. */
export function groupByLetter<T extends { term: string }>(items: T[]): [string, T[]][] {
  const map = new Map<string, T[]>();
  for (const item of [...items].sort((a, b) => a.term.localeCompare(b.term))) {
    const letter = item.term.charAt(0).toUpperCase();
    map.set(letter, [...(map.get(letter) ?? []), item]);
  }
  return [...map.entries()];
}

export function GlossaryPage() {
  const [query, setQuery] = useState('');
  const groups = useMemo(() => groupByLetter(filterGlossary(GLOSSARY, query)), [query]);
  const total = groups.reduce((n, [, items]) => n + items.length, 0);

  return (
    <>
      <PageHeader
        eyebrow="Knowledge Base"
        title="Term Glossary"
        subtitle={`${GLOSSARY.length} enterprise agentic AI terms in plain English, each with where it appears in this project.`}
      />
      <div className="search-box" style={{ marginBottom: 12 }}>
        <Icon name="search" size={16} />
        <label htmlFor="glossary-search" className="sr-only">Search terms</label>
        <input id="glossary-search" type="search" placeholder="Search terms, definitions or places" value={query} onChange={(e) => setQuery(e.target.value)} />
      </div>
      <p className="small muted" aria-live="polite">{total} term(s) shown</p>
      <Card delay={60}>
        {groups.length === 0 ? (
          <EmptyState title="No matching terms" text="Clear the search to see the full glossary." />
        ) : (
          groups.map(([letter, items]) => (
            <section key={letter} aria-label={`Terms starting with ${letter}`}>
              <h2 className="letter-head">{letter}</h2>
              <dl>
                {items.map((t) => (
                  <div className="term" key={t.term}>
                    <dt>{t.term}</dt>
                    <dd>{t.definition}</dd>
                    <dd className="where"><strong>Where it appears here:</strong> {t.where}</dd>
                  </div>
                ))}
              </dl>
            </section>
          ))
        )}
      </Card>
    </>
  );
}

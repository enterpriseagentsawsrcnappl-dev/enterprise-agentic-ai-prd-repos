import { useMemo, useState } from 'react';
import { PageHeader } from '../../components/ui';
import { TOOLS, TOOL_CATEGORIES, type ToolCategory } from '../../content/tools';

export function filterTools(query: string, category: ToolCategory | 'All') {
  const q = query.trim().toLowerCase();
  return TOOLS.filter(
    (t) =>
      (category === 'All' || t.category === category) &&
      (!q || `${t.name} ${t.role} ${t.why}`.toLowerCase().includes(q)),
  );
}

export function ToolsFrameworksPage() {
  const [category, setCategory] = useState<ToolCategory | 'All'>('All');
  const [query, setQuery] = useState('');
  const items = useMemo(() => filterTools(query, category), [query, category]);

  return (
    <>
      <PageHeader
        eyebrow="Knowledge Base"
        title="Tools & Frameworks"
        subtitle={`${TOOLS.length} technologies used in this project, with the version, the role each plays and why it was chosen.`}
      />
      <div className="row" style={{ marginBottom: 12 }}>
        <div className="search-box" style={{ flex: 1, minWidth: 220 }}>
          <label htmlFor="tools-search" className="sr-only">Search tools</label>
          <input id="tools-search" type="search" placeholder="Search technologies" value={query} onChange={(e) => setQuery(e.target.value)} />
        </div>
      </div>
      <div className="chips" role="group" aria-label="Filter by category" style={{ marginBottom: 16 }}>
        {(['All', ...TOOL_CATEGORIES] as const).map((c) => (
          <button
            key={c}
            type="button"
            className={`filter-chip ${category === c ? 'filter-chip-active' : ''}`}
            aria-pressed={category === c}
            onClick={() => setCategory(c)}
          >
            {c}
          </button>
        ))}
      </div>
      <p className="small muted" aria-live="polite">{items.length} shown</p>
      <div className="tool-grid">
        {items.map((t, i) => (
          <article key={t.name} className="card enter tool-card" style={{ animationDelay: `${Math.min(i, 14) * 35}ms`, margin: 0 }}>
            <span className="pill pill-info" style={{ alignSelf: 'flex-start' }}>{t.category}</span>
            <h3>{t.name}</h3>
            <span className="version">version {t.version}</span>
            <p className="small"><strong>Role:</strong> {t.role}</p>
            <p className="small muted"><strong>Why:</strong> {t.why}</p>
          </article>
        ))}
      </div>
    </>
  );
}

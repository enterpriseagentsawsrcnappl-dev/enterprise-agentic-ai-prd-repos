import { useState } from 'react';
import { CODE_TOPICS } from '../../content/codeExplainer';
import { Card, PageHeader, TabBar } from '../../components/ui';

export function CodeExplainerPage() {
  const [active, setActive] = useState<string>(CODE_TOPICS[0].id);
  const topic = CODE_TOPICS.find((t) => t.id === active) ?? CODE_TOPICS[0];

  return (
    <>
      <PageHeader
        eyebrow="Knowledge Base"
        title="Code Explainer"
        subtitle="A guided walk through the key code: where it lives, a short excerpt, and what to notice. Excerpts illustrate the concept and may differ from the file."
      />
      <TabBar
        label="Code topics"
        tabs={CODE_TOPICS.map((t) => ({ id: t.id, label: t.title }))}
        active={topic.id}
        onChange={setActive}
      />
      <div role="tabpanel" aria-label={topic.title} key={topic.id} className="explainer-body">
        <Card title={topic.title} delay={0}>
          <p>
            <strong>Purpose.</strong> {topic.purpose}
          </p>
          <h3>Key files</h3>
          <div className="row">
            {topic.filePaths.map((p) => (
              <code key={p} className="file-path">{p}</code>
            ))}
          </div>
          <h3>Illustrative excerpt</h3>
          <pre className="snippet" tabIndex={0} aria-label={`Code excerpt for ${topic.title}`}>{topic.snippet}</pre>
          <h3>What to notice</h3>
          <ul className="notice-list">
            {topic.notice.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        </Card>
      </div>
    </>
  );
}

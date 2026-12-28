import { Link } from 'react-router-dom';
import { EmptyState, PageHeader } from '../components/ui';

export function NotFoundPage() {
  return (
    <>
      <PageHeader title="Page not found" subtitle="The link may be out of date, or the page may have moved." />
      <EmptyState title="Nothing here" text="Use the sidebar to pick a section." icon="agents" />
      <p style={{ textAlign: 'center' }}>
        <Link to="/">Back to the dashboard</Link>
      </p>
    </>
  );
}

import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../api/client';
import type { Approval, Page } from '../../api/types';
import { useAuth } from '../../auth/AuthContext';
import { Card, EmptyState, ErrorBanner, NotPermitted, PageHeader, Skeleton, StatusPill, useToast } from '../../components/ui';
import { Icon } from '../../components/icons';
import { useAsync, usePolling } from '../../hooks/useAsync';

/** Pending human-in-the-loop approvals. Polls every 5 seconds. */
export function ApprovalsPage() {
  const { can } = useAuth();
  const toast = useToast();
  const approvals = useAsync(() => api<Page<Approval>>('/v1/approvals', { query: { status: 'pending', limit: 50 } }), []);
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);

  usePolling(approvals.reload, 5000);

  const decide = async (a: Approval, decision: 'approve' | 'reject') => {
    setBusy(a.id);
    setError(null);
    try {
      await api<Approval>(`/v1/approvals/${a.id}/decision`, {
        method: 'POST',
        body: { decision, reason: reasons[a.id]?.trim() || undefined },
      });
      toast(`${a.tool_name}: ${decision === 'approve' ? 'approved' : 'rejected'}`, decision === 'approve' ? 'good' : 'info');
      approvals.reload();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(null);
    }
  };

  if (approvals.forbidden) return <NotPermitted permission="approvals:decide" />;

  const items = approvals.data?.items ?? [];

  return (
    <>
      <PageHeader
        eyebrow="Workspace"
        title="Approvals"
        subtitle="Tool calls that need a human decision before they run. The list refreshes every 5 seconds."
        actions={<span className="chip"><span className="pulse-dot" aria-hidden="true" /> live</span>}
      />
      <ErrorBanner error={error} />
      {approvals.error !== null && approvals.data === null ? (
        <ErrorBanner error={approvals.error} onRetry={approvals.reload} />
      ) : approvals.data === null ? (
        <Skeleton lines={5} />
      ) : items.length === 0 ? (
        <EmptyState title="Nothing waiting" text="When an agent needs approval for a risky tool, it appears here." icon="approvals" />
      ) : (
        <div className="stack">
          {items.map((a, i) => (
            <Card key={a.id} delay={i * 60} title={<><code>{a.tool_name}</code></>} aside={<StatusPill status={a.risk} label={`risk: ${a.risk.replace('_', ' ')}`} />}>
              <div className="meta" style={{ marginBottom: 10 }}>
                <span>requested by {a.requested_by}</span>
                <span>run <Link to={`/runs/${a.run_id}`}>{a.run_id.slice(0, 8)}</Link></span>
                <span>{new Date(a.created_at).toLocaleString()}</span>
                {a.expires_at && <span>expires {new Date(a.expires_at).toLocaleString()}</span>}
              </div>
              <h3 className="small muted">Arguments</h3>
              <pre className="code-block">{JSON.stringify(a.arguments, null, 2)}</pre>
              <div className="field" style={{ marginTop: 10 }}>
                <label htmlFor={`reason-${a.id}`}>Reason (optional)</label>
                <input id={`reason-${a.id}`} value={reasons[a.id] ?? ''} onChange={(e) => setReasons({ ...reasons, [a.id]: e.target.value })} />
              </div>
              <div className="row">
                {can('approvals:decide') ? (
                  <>
                    <button className="btn btn-good" disabled={busy === a.id} onClick={() => decide(a, 'approve')}>
                      <Icon name="check" size={16} /> Approve
                    </button>
                    <button className="btn btn-bad" disabled={busy === a.id} onClick={() => decide(a, 'reject')}>
                      <Icon name="x" size={16} /> Reject
                    </button>
                  </>
                ) : (
                  <span className="small muted">You can view approvals but not decide them.</span>
                )}
              </div>
            </Card>
          ))}
        </div>
      )}
    </>
  );
}

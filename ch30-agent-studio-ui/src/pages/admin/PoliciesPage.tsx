import { useState, type FormEvent } from 'react';
import { api } from '../../api/client';
import type { Page, PolicyBundle, PolicyDecisionRecord, PolicySimulation } from '../../api/types';
import { Card, EmptyState, ErrorBanner, LoadMore, NotPermitted, PageHeader, Skeleton, StatusPill, useToast } from '../../components/ui';
import { useAsync } from '../../hooks/useAsync';
import { usePaged } from '../../hooks/usePaged';

export function PoliciesPage() {
  const bundle = useAsync(() => api<PolicyBundle>('/v1/policies'), []);
  const decisions = usePaged<PolicyDecisionRecord>((p) => api<Page<PolicyDecisionRecord>>('/v1/policies/decisions', { query: p }), (d) => d.id, []);

  return (
    <>
      <PageHeader
        eyebrow="Administration"
        title="Policies"
        subtitle="Open Policy Agent (OPA) bundles that decide allow or deny for tools, memory and data access. Use the simulator to test a request before it happens."
      />
      {bundle.forbidden ? (
        <NotPermitted permission="policies:read" />
      ) : bundle.error !== null ? (
        <ErrorBanner error={bundle.error} onRetry={bundle.reload} />
      ) : bundle.loading && !bundle.data ? (
        <Skeleton lines={5} />
      ) : bundle.data ? (
        <div className="grid grid-3" style={{ marginBottom: 16 }}>
          <Card delay={0}>
            <div className="kpi-label">Bundle</div>
            <div className="kpi-value" style={{ fontSize: '1.3rem' }}>{bundle.data.bundle}</div>
            <div className="kpi-hint">version {bundle.data.version} · engine {bundle.data.engine}</div>
          </Card>
          <Card delay={80}>
            <div className="kpi-label">OPA backend</div>
            <div style={{ marginTop: 10 }}><StatusPill status={bundle.data.backend_status} /></div>
          </Card>
          <Card delay={160}>
            <div className="kpi-label">Rules</div>
            <div className="kpi-value">{bundle.data.rules.length}</div>
          </Card>
        </div>
      ) : null}

      <div className="two-col">
        <Simulator />
        <Card title="Rules" delay={120}>
          {bundle.data && bundle.data.rules.length > 0 ? (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Rule</th>
                    <th scope="col">Description</th>
                    <th scope="col">Applies to</th>
                  </tr>
                </thead>
                <tbody>
                  {bundle.data.rules.map((r) => (
                    <tr key={r.id}>
                      <td><code>{r.id}</code></td>
                      <td>{r.description}</td>
                      <td className="small">{r.applies_to}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState title="No rules loaded" text="The bundle is empty or OPA is unavailable." icon="admin" />
          )}
        </Card>
      </div>

      <Card title="Recent decisions" delay={180}>
        {decisions.forbidden ? (
          <NotPermitted permission="policies:read" />
        ) : decisions.error !== null ? (
          <ErrorBanner error={decisions.error} onRetry={decisions.reload} />
        ) : decisions.loading ? (
          <Skeleton lines={4} />
        ) : decisions.items.length === 0 ? (
          <EmptyState title="No decisions yet" />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">When</th>
                  <th scope="col">Subject</th>
                  <th scope="col">Action</th>
                  <th scope="col">Resource</th>
                  <th scope="col">Decision</th>
                  <th scope="col">Reason</th>
                </tr>
              </thead>
              <tbody>
                {decisions.items.map((d) => (
                  <tr key={d.id}>
                    <td className="small">{new Date(d.created_at).toLocaleString()}</td>
                    <td>{d.subject}</td>
                    <td><code>{d.action}</code></td>
                    <td><code>{d.resource}</code></td>
                    <td><StatusPill status={d.decision} /></td>
                    <td className="small">{d.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <LoadMore onClick={decisions.loadMore} loading={decisions.loadingMore} visible={decisions.hasMore} />
      </Card>
    </>
  );
}

function Simulator() {
  const toast = useToast();
  const [roles, setRoles] = useState('agent_developer');
  const [action, setAction] = useState('tool:invoke');
  const [resource, setResource] = useState('tool:refund_payment');
  const [risk, setRisk] = useState('financial');
  const [result, setResult] = useState<PolicySimulation | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const run = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await api<PolicySimulation>('/v1/policies/simulate', {
        method: 'POST',
        body: {
          subject_roles: roles.split(',').map((r) => r.trim()).filter(Boolean),
          action,
          resource,
          risk: risk || undefined,
        },
      });
      setResult(res);
    } catch (err) {
      setError(err);
      toast('Simulation failed', 'bad');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title="Policy simulator" delay={60}>
      <form onSubmit={run} noValidate>
        <div className="field">
          <label htmlFor="sim-roles">Subject roles (comma separated)</label>
          <input id="sim-roles" value={roles} onChange={(e) => setRoles(e.target.value)} />
        </div>
        <div className="form-grid">
          <div className="field">
            <label htmlFor="sim-action">Action</label>
            <input id="sim-action" value={action} onChange={(e) => setAction(e.target.value)} required />
          </div>
          <div className="field">
            <label htmlFor="sim-risk">Risk</label>
            <select id="sim-risk" value={risk} onChange={(e) => setRisk(e.target.value)}>
              <option value="">none</option>
              <option value="read_only">read_only</option>
              <option value="internal_write">internal_write</option>
              <option value="external_write">external_write</option>
              <option value="destructive">destructive</option>
              <option value="financial">financial</option>
            </select>
          </div>
          <div className="field span-2">
            <label htmlFor="sim-resource">Resource</label>
            <input id="sim-resource" value={resource} onChange={(e) => setResource(e.target.value)} required />
          </div>
        </div>
        <button className="btn btn-primary" type="submit" disabled={busy || !action.trim() || !resource.trim()}>
          {busy ? 'Evaluating...' : 'Simulate'}
        </button>
      </form>
      <ErrorBanner error={error} />
      {result && (
        <div className="stack" style={{ marginTop: 14 }} aria-live="polite">
          <div className="row">
            <StatusPill status={result.decision} label={result.decision.toUpperCase()} />
            <span className="small muted">policy version {result.policy_version}</span>
          </div>
          <p>{result.explanation}</p>
          {result.reasons.length > 0 && (
            <ul className="small">
              {result.reasons.map((r) => <li key={r}>{r}</li>)}
            </ul>
          )}
        </div>
      )}
    </Card>
  );
}

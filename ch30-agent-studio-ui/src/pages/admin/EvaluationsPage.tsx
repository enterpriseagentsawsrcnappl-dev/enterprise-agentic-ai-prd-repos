import { useState, type FormEvent } from 'react';
import { api } from '../../api/client';
import type { Agent, EvalReport, EvalSuite, Page } from '../../api/types';
import { BarRow, Card, EmptyState, ErrorBanner, LoadMore, NotPermitted, PageHeader, Skeleton, StatusPill, useToast } from '../../components/ui';
import { useAsync } from '../../hooks/useAsync';
import { usePaged } from '../../hooks/usePaged';
import { gateChecks } from '../../lib/evaluation';
import { formatPercent } from '../../lib/helpers';

export function EvaluationsPage() {
  const toast = useToast();
  const suites = useAsync(() => api<EvalSuite[]>('/v1/evaluations/suites'), []);
  const agents = useAsync(() => api<Page<Agent>>('/v1/agents', { query: { limit: 100 } }), []);
  const history = usePaged<EvalReport>((p) => api<Page<EvalReport>>('/v1/evaluations/runs', { query: p }), (r) => r.id, []);
  const [suite, setSuite] = useState('');
  const [agentId, setAgentId] = useState('');
  const [report, setReport] = useState<EvalReport | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const selectedSuite = (suites.data ?? []).find((s) => s.name === (suite || suites.data?.[0]?.name));
  const chosenAgent = agentId || agents.data?.items[0]?.id || '';

  const run = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedSuite || !chosenAgent) return;
    setRunning(true);
    setError(null);
    try {
      const res = await api<EvalReport>('/v1/evaluations/runs', {
        method: 'POST',
        body: { suite: selectedSuite.name, agent_id: chosenAgent },
      });
      setReport(res);
      toast(res.gate_passed ? 'Release gate PASS' : 'Release gate FAIL', res.gate_passed ? 'good' : 'bad');
      history.reload();
    } catch (err) {
      setError(err);
    } finally {
      setRunning(false);
    }
  };

  if (suites.forbidden) return <NotPermitted permission="evaluations:run" />;

  return (
    <>
      <PageHeader
        eyebrow="Administration"
        title="Evaluations"
        subtitle="Run a golden dataset against an agent. Each metric is compared with the suite's release gate; every metric must pass for the gate to pass."
      />
      <div className="grid grid-2">
        <Card title="Run a suite" delay={0}>
          {suites.error !== null ? (
            <ErrorBanner error={suites.error} onRetry={suites.reload} />
          ) : suites.loading ? (
            <Skeleton lines={3} />
          ) : (
            <form onSubmit={run} noValidate>
              <div className="form-grid">
                <div className="field">
                  <label htmlFor="eval-suite">Suite</label>
                  <select id="eval-suite" value={selectedSuite?.name ?? ''} onChange={(e) => setSuite(e.target.value)}>
                    {(suites.data ?? []).map((s) => <option key={s.name} value={s.name}>{s.name} ({s.cases} cases)</option>)}
                  </select>
                </div>
                <div className="field">
                  <label htmlFor="eval-agent">Agent</label>
                  <select id="eval-agent" value={chosenAgent} onChange={(e) => setAgentId(e.target.value)}>
                    {(agents.data?.items ?? []).map((a) => <option key={a.id} value={a.id}>{a.name} (v{a.version})</option>)}
                  </select>
                </div>
              </div>
              {selectedSuite && <p className="small muted">{selectedSuite.description}</p>}
              <button className="btn btn-primary" type="submit" disabled={running || !selectedSuite || !chosenAgent}>
                {running ? 'Running evaluation...' : 'Run evaluation'}
              </button>
            </form>
          )}
          <ErrorBanner error={error} />
        </Card>

        <Card title="Release gate" delay={80} aside={report ? <StatusPill status={report.gate_passed ? 'PASS' : 'FAIL'} label={report.gate_passed ? 'PASS' : 'FAIL'} /> : undefined}>
          {!report ? (
            <EmptyState title="No report yet" text="Run a suite to see metric bars and the gate result." icon="approvals" />
          ) : (
            <>
              <p className="small muted">
                {report.suite} · agent v{report.agent_version} · model {report.model} · dataset {report.dataset_version}
              </p>
              {gateChecks(report, selectedSuite?.gate ?? null).map((c) => (
                <BarRow
                  key={c.key}
                  label={`${c.label} (min ${formatPercent(c.min)})`}
                  value={c.value}
                  max={1}
                  display={`${formatPercent(c.value)} ${c.passed ? 'PASS' : 'FAIL'}`}
                  tone={c.passed ? 'good' : 'bad'}
                />
              ))}
            </>
          )}
        </Card>
      </div>

      {report && (
        <Card title={`Cases (${report.cases.filter((c) => c.passed).length} of ${report.cases.length} passed)`} delay={120}>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Case</th>
                  <th scope="col">Question</th>
                  <th scope="col">Result</th>
                  <th scope="col">Answer preview</th>
                </tr>
              </thead>
              <tbody>
                {report.cases.map((c) => (
                  <tr key={c.id}>
                    <td><code>{c.id}</code></td>
                    <td>{c.question}</td>
                    <td><StatusPill status={c.passed ? 'PASS' : 'FAIL'} /></td>
                    <td className="small">{c.answer_preview}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <Card title="History" delay={160}>
        {history.forbidden ? (
          <NotPermitted permission="evaluations:run" />
        ) : history.error !== null ? (
          <ErrorBanner error={history.error} onRetry={history.reload} />
        ) : history.loading ? (
          <Skeleton lines={3} />
        ) : history.items.length === 0 ? (
          <p className="muted">No evaluation runs yet.</p>
        ) : (
          <ul className="list">
            {history.items.map((r) => (
              <li key={r.id} className="row spread">
                <span>{r.suite} · v{r.agent_version} · {new Date(r.completed_at).toLocaleString()}</span>
                <StatusPill status={r.gate_passed ? 'PASS' : 'FAIL'} />
              </li>
            ))}
          </ul>
        )}
        <LoadMore onClick={history.loadMore} loading={history.loadingMore} visible={history.hasMore} />
      </Card>
    </>
  );
}

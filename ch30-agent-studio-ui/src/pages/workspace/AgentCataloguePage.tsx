import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../api/client';
import type { Agent, Page } from '../../api/types';
import { useAuth } from '../../auth/AuthContext';
import { EmptyState, ErrorBanner, LoadMore, Modal, NotPermitted, PageHeader, Skeleton, StatusPill, useToast } from '../../components/ui';
import { Icon } from '../../components/icons';
import { usePaged } from '../../hooks/usePaged';

const TEMPLATE_BLURB: Record<string, string> = {
  research: 'Plans, searches the knowledge base and cites sources.',
  workflow: 'Runs multi-step business workflows with approval gates.',
  knowledge: 'Grounded Q and A over selected collections.',
};

export function AgentCataloguePage() {
  const { can } = useAuth();
  const toast = useToast();
  const [creating, setCreating] = useState(false);
  const [deciding, setDeciding] = useState<{ agent: Agent; decision: 'publish' | 'reject' } | null>(null);
  const [reason, setReason] = useState('');
  const [busyId, setBusyId] = useState<string | null>(null);
  const [form, setForm] = useState({ name: '', description: '', framework: 'langgraph', template: 'research' });

  const list = usePaged<Agent>(
    (p) => api<Page<Agent>>('/v1/agents', { query: p }),
    (a) => a.id,
    [],
  );

  const act = async (agent: Agent, path: string, body?: unknown) => {
    setBusyId(agent.id);
    try {
      await api<Agent>(`/v1/agents/${agent.id}/${path}`, { method: 'POST', body });
      toast(`Agent ${agent.name}: ${path}`, 'good');
      list.reload();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Action failed', 'bad');
    } finally {
      setBusyId(null);
    }
  };

  const create = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api<Agent>('/v1/agents', {
        method: 'POST',
        body: { ...form, configuration: { system_prompt: '', tools: [], max_steps: 8, token_budget: 20000 } },
      });
      toast('Agent created as draft', 'good');
      setCreating(false);
      setForm({ name: '', description: '', framework: 'langgraph', template: 'research' });
      list.reload();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Could not create agent', 'bad');
    }
  };

  const decide = async () => {
    if (!deciding) return;
    const { agent, decision } = deciding;
    await act(agent, 'approve', { decision, reason: reason.trim() || undefined });
    setDeciding(null);
    setReason('');
  };

  return (
    <>
      <PageHeader
        eyebrow="Workspace"
        title="Agent Catalogue"
        subtitle="Agents move from draft to pending approval to active. Only approved versions can run."
        actions={can('agents:write') && <button className="btn btn-primary" onClick={() => setCreating(true)}><Icon name="agents" size={16} /> New agent</button>}
      />

      {list.forbidden ? (
        <NotPermitted permission="agents:read" />
      ) : list.error !== null ? (
        <ErrorBanner error={list.error} onRetry={list.reload} />
      ) : list.loading ? (
        <Skeleton lines={6} />
      ) : list.items.length === 0 ? (
        <EmptyState title="No agents yet" text="Create one from a template to get started." />
      ) : (
        <div className="agent-grid">
          {list.items.map((a, i) => (
            <article key={a.id} className="card enter agent-card" style={{ animationDelay: `${Math.min(i, 10) * 60}ms` }}>
              <div className="row spread">
                <h3>{a.name}</h3>
                <StatusPill status={a.status} />
              </div>
              <p className="muted small">{a.description || 'No description'}</p>
              <div className="meta">
                <span>v{a.version}</span>
                <span>{a.framework}</span>
                <span>{a.template}</span>
              </div>
              <p className="small muted">{TEMPLATE_BLURB[a.template]}</p>
              <div className="card-actions">
                <Link className="btn btn-sm" to={`/agents/${a.id}`}>Open editor</Link>
                {a.status === 'draft' && can('agents:submit') && (
                  <button className="btn btn-sm btn-primary" disabled={busyId === a.id} onClick={() => act(a, 'submit')}>Submit for review</button>
                )}
                {a.status === 'pending_approval' && can('agents:approve') && (
                  <>
                    <button className="btn btn-sm btn-good" disabled={busyId === a.id} onClick={() => setDeciding({ agent: a, decision: 'publish' })}>Publish</button>
                    <button className="btn btn-sm btn-bad" disabled={busyId === a.id} onClick={() => setDeciding({ agent: a, decision: 'reject' })}>Reject</button>
                  </>
                )}
              </div>
            </article>
          ))}
        </div>
      )}
      <LoadMore onClick={list.loadMore} loading={list.loadingMore} visible={list.hasMore} />

      <Modal
        open={creating}
        title="New agent"
        onClose={() => setCreating(false)}
      >
        <form id="new-agent" onSubmit={create}>
          <div className="field">
            <label htmlFor="agent-name">Name</label>
            <input id="agent-name" required maxLength={80} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="agent-desc">Description</label>
            <textarea id="agent-desc" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          </div>
          <div className="form-grid">
            <div className="field">
              <label htmlFor="agent-framework">Framework</label>
              <select id="agent-framework" value={form.framework} onChange={(e) => setForm({ ...form, framework: e.target.value })}>
                <option value="langgraph">LangGraph</option>
                <option value="strands">Strands</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="agent-template">Template</label>
              <select id="agent-template" value={form.template} onChange={(e) => setForm({ ...form, template: e.target.value })}>
                <option value="research">Research</option>
                <option value="workflow">Workflow</option>
                <option value="knowledge">Knowledge</option>
              </select>
            </div>
          </div>
          <div className="modal-foot" style={{ padding: 0 }}>
            <button type="button" className="btn" onClick={() => setCreating(false)}>Cancel</button>
            <button type="submit" className="btn btn-primary" form="new-agent" disabled={!form.name.trim()}>Create draft</button>
          </div>
        </form>
      </Modal>

      <Modal
        open={deciding !== null}
        title={deciding?.decision === 'publish' ? `Publish ${deciding.agent.name}?` : `Reject ${deciding?.agent.name ?? ''}?`}
        onClose={() => setDeciding(null)}
        footer={
          <>
            <button className="btn" onClick={() => setDeciding(null)}>Cancel</button>
            <button className={`btn ${deciding?.decision === 'publish' ? 'btn-good' : 'btn-bad'}`} onClick={decide}>
              Confirm {deciding?.decision}
            </button>
          </>
        }
      >
        <div className="field">
          <label htmlFor="decision-reason">Reason (recorded in the audit log)</label>
          <textarea id="decision-reason" value={reason} onChange={(e) => setReason(e.target.value)} />
        </div>
      </Modal>
    </>
  );
}

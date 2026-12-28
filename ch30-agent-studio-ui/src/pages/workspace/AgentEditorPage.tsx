import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { Link, useParams } from 'react-router-dom';
import { api } from '../../api/client';
import type { Agent, Tool } from '../../api/types';
import { useAuth } from '../../auth/AuthContext';
import { Card, EmptyState, ErrorBanner, NotPermitted, PageHeader, Skeleton, StatusPill, useToast } from '../../components/ui';
import { useAsync } from '../../hooks/useAsync';
import { validateJsonObject } from '../../lib/helpers';

export function AgentEditorPage() {
  const { id = '' } = useParams();
  const { can } = useAuth();
  const toast = useToast();
  const agent = useAsync(() => api<Agent>(`/v1/agents/${id}`), [id]);
  const tools = useAsync(() => api<Tool[]>(`/v1/agents/${id}/tools`), [id]);

  const [description, setDescription] = useState('');
  const [configText, setConfigText] = useState('{}');
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<unknown>(null);

  useEffect(() => {
    if (agent.data) {
      setDescription(agent.data.description);
      setConfigText(JSON.stringify(agent.data.configuration, null, 2));
    }
  }, [agent.data]);

  const check = useMemo(() => validateJsonObject(configText), [configText]);

  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (!check.ok) return;
    setSaving(true);
    setSaveError(null);
    try {
      const updated = await api<Agent>(`/v1/agents/${id}`, {
        method: 'PATCH',
        body: { description, configuration: check.value },
      });
      agent.setData(updated);
      toast(`Saved as version ${updated.version}. Status is now draft.`, 'good');
    } catch (err) {
      setSaveError(err);
    } finally {
      setSaving(false);
    }
  };

  const submit = async () => {
    try {
      const updated = await api<Agent>(`/v1/agents/${id}/submit`, { method: 'POST' });
      agent.setData(updated);
      toast('Submitted for approval', 'good');
    } catch (err) {
      setSaveError(err);
    }
  };

  if (agent.forbidden) return <NotPermitted permission="agents:read" />;
  if (agent.error !== null) return <ErrorBanner error={agent.error} onRetry={agent.reload} />;
  if (agent.loading || !agent.data) return <Skeleton lines={8} />;

  const a = agent.data;
  const readOnly = !can('agents:write');

  return (
    <>
      <PageHeader
        eyebrow={<>Agent <Link to="/agents">catalogue</Link></>}
        title={a.name}
        subtitle={`${a.framework} · ${a.template} template · version ${a.version}`}
        actions={
          <>
            <StatusPill status={a.status} />
            {a.status === 'draft' && can('agents:submit') && (
              <button className="btn btn-primary" onClick={submit}>Submit for approval</button>
            )}
          </>
        }
      />

      <div className="grid grid-2">
        <Card title="Configuration" delay={0}>
          <ErrorBanner error={saveError} />
          <form onSubmit={save} noValidate>
            <div className="field">
              <label htmlFor="agent-description">Description</label>
              <textarea id="agent-description" value={description} onChange={(e) => setDescription(e.target.value)} disabled={readOnly} />
            </div>
            <div className="field">
              <label htmlFor="agent-config">Configuration (JSON object)</label>
              <textarea
                id="agent-config"
                className="mono"
                style={{ minHeight: 240 }}
                value={configText}
                onChange={(e) => setConfigText(e.target.value)}
                disabled={readOnly}
                aria-invalid={!check.ok}
                aria-describedby="config-hint"
                spellCheck={false}
              />
              {check.ok ? (
                <p id="config-hint" className="hint">Valid JSON object. Changes reset status to draft and bump the version.</p>
              ) : (
                <p id="config-hint" className="field-error" role="alert">{check.error}</p>
              )}
            </div>
            <button type="submit" className="btn btn-primary" disabled={!check.ok || saving || readOnly}>
              {saving ? 'Saving...' : 'Save changes'}
            </button>
          </form>
        </Card>

        <Card title="Tools available to this agent" delay={100}>
          {tools.forbidden ? (
            <NotPermitted permission="tools:read" />
          ) : tools.error !== null ? (
            <ErrorBanner error={tools.error} onRetry={tools.reload} />
          ) : tools.loading ? (
            <Skeleton lines={4} />
          ) : !tools.data || tools.data.length === 0 ? (
            <EmptyState title="No tools bound" text="Add tool names to configuration.tools to expose them." />
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Tool</th>
                    <th scope="col">Risk</th>
                    <th scope="col">Trust</th>
                    <th scope="col">Enabled</th>
                  </tr>
                </thead>
                <tbody>
                  {tools.data.map((t) => (
                    <tr key={t.name}>
                      <td>
                        <code>{t.name}</code>
                        <div className="small muted">{t.description}</div>
                      </td>
                      <td><StatusPill status={t.risk} /></td>
                      <td className="small">{t.trust_level}</td>
                      <td>{t.enabled ? <StatusPill status="enabled" /> : <StatusPill status="disabled" />}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>

      <Card title="Versioning" delay={180}>
        <div className="meta">
          <span>version {a.version}</span>
          <span>created {new Date(a.created_at).toLocaleString()}</span>
          <span>updated {new Date(a.updated_at).toLocaleString()}</span>
          <span>max steps {a.configuration.max_steps}</span>
          <span>token budget {a.configuration.token_budget}</span>
        </div>
      </Card>
    </>
  );
}

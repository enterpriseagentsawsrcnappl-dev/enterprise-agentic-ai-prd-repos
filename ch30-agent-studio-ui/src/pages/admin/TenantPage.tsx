import { useEffect, useState, type FormEvent } from 'react';
import { api } from '../../api/client';
import type { Tenant, TenantQuotas, TenantUsage } from '../../api/types';
import { BarRow, Card, ErrorBanner, NotPermitted, PageHeader, Skeleton, StatusPill, useToast } from '../../components/ui';
import { useAsync } from '../../hooks/useAsync';
import { formatBytes, usagePercent } from '../../lib/helpers';

const QUOTA_FIELDS: { key: keyof TenantQuotas; label: string }[] = [
  { key: 'max_concurrent_runs', label: 'Max concurrent runs' },
  { key: 'max_tokens_per_run', label: 'Max tokens per run' },
  { key: 'requests_per_minute', label: 'Requests per minute' },
  { key: 'max_storage_mb', label: 'Max storage (MB)' },
  { key: 'max_connectors', label: 'Max connectors' },
];

export function TenantPage() {
  const toast = useToast();
  const tenant = useAsync(() => api<Tenant>('/v1/tenants/current'), []);
  const usage = useAsync(() => api<TenantUsage>('/v1/tenants/current/usage'), []);
  const [quotas, setQuotas] = useState<TenantQuotas | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    if (tenant.data) setQuotas(tenant.data.quotas);
  }, [tenant.data]);

  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (!quotas) return;
    setSaving(true);
    setError(null);
    try {
      const updated = await api<TenantQuotas>('/v1/tenants/current/quotas', { method: 'PUT', body: quotas });
      setQuotas(updated);
      tenant.setData((t) => (t ? { ...t, quotas: updated } : t));
      toast('Quotas saved', 'good');
      usage.reload();
    } catch (err) {
      setError(err);
    } finally {
      setSaving(false);
    }
  };

  if (tenant.forbidden) return <NotPermitted permission="tenants:manage" />;
  if (tenant.error !== null) return <ErrorBanner error={tenant.error} onRetry={tenant.reload} />;
  if (tenant.loading || !tenant.data || !quotas) return <Skeleton lines={8} />;

  const t = tenant.data;
  const u = usage.data;

  return (
    <>
      <PageHeader
        eyebrow="Administration"
        title="Tenant & Quotas"
        subtitle={`${t.name} (${t.slug}). Quotas cap what this tenant can consume. Usage bars compare current use with the limit.`}
        actions={<StatusPill status={t.status} />}
      />

      <div className="grid grid-2">
        <Card title="Usage against quotas" delay={0}>
          {usage.error !== null ? (
            <ErrorBanner error={usage.error} onRetry={usage.reload} />
          ) : !u ? (
            <Skeleton lines={4} />
          ) : (
            <>
              <BarRow
                label={`Concurrent runs (${u.concurrent_runs} / ${quotas.max_concurrent_runs})`}
                value={u.concurrent_runs}
                max={quotas.max_concurrent_runs}
                display={`${Math.round(usagePercent(u.concurrent_runs, quotas.max_concurrent_runs))}%`}
                tone={usagePercent(u.concurrent_runs, quotas.max_concurrent_runs) > 80 ? 'warn' : 'accent'}
              />
              <BarRow
                label={`Storage (${formatBytes(u.storage_bytes)} / ${quotas.max_storage_mb} MB)`}
                value={u.storage_bytes}
                max={quotas.max_storage_mb * 1024 * 1024}
                display={`${Math.round(usagePercent(u.storage_bytes, quotas.max_storage_mb * 1024 * 1024))}%`}
                tone={usagePercent(u.storage_bytes, quotas.max_storage_mb * 1024 * 1024) > 80 ? 'warn' : 'good'}
              />
              <BarRow label={`Runs today: ${u.runs_today}`} value={u.runs_today} max={Math.max(u.runs_today, 1)} display={String(u.runs_today)} />
              <BarRow label={`Tokens today: ${u.tokens_today.toLocaleString()}`} value={u.tokens_today} max={Math.max(u.tokens_today, quotas.max_tokens_per_run, 1)} display={u.tokens_today.toLocaleString()} tone="good" />
              <p className="small muted">Documents indexed: {u.documents}. Tokens today are compared with the largest single-run limit for scale only.</p>
            </>
          )}
        </Card>

        <Card title="Edit quotas" delay={80}>
          <ErrorBanner error={error} />
          <form onSubmit={save} noValidate>
            <div className="form-grid">
              {QUOTA_FIELDS.map((f) => (
                <div className="field" key={f.key}>
                  <label htmlFor={`quota-${f.key}`}>{f.label}</label>
                  <input
                    id={`quota-${f.key}`}
                    type="number"
                    min={0}
                    value={quotas[f.key]}
                    onChange={(e) => setQuotas({ ...quotas, [f.key]: Number(e.target.value) })}
                  />
                </div>
              ))}
            </div>
            <button className="btn btn-primary" type="submit" disabled={saving}>{saving ? 'Saving...' : 'Save quotas'}</button>
          </form>
        </Card>
      </div>

      <Card title="Tenant settings" delay={160}>
        <div className="meta">
          <span>id {t.id}</span>
          <span>memory {t.memory_enabled ? 'enabled' : 'disabled'}</span>
        </div>
      </Card>
    </>
  );
}

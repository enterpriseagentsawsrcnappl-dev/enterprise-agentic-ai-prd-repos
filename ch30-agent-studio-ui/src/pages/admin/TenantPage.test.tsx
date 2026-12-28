import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { TenantPage } from './TenantPage';
import { mockFetch, reply } from '../../test/fetchMock';
import { ADMIN_USER, BUSINESS_USER, TENANT, TENANT_USAGE } from '../../test/fixtures';
import { renderWithProviders } from '../../test/render';

const TENANT_ROUTE = ['GET', '/v1/tenants/current', reply(TENANT)] as const;
const USAGE_ROUTE = ['GET', '/v1/tenants/current/usage', reply(TENANT_USAGE)] as const;

describe('TenantPage', () => {
  it('shows the tenant name, status, memory setting and usage against each quota', async () => {
    mockFetch([[...TENANT_ROUTE], [...USAGE_ROUTE]]);
    renderWithProviders(<TenantPage />, { user: ADMIN_USER });
    expect(await screen.findByRole('heading', { name: 'Tenant & Quotas' })).toBeTruthy();
    expect(screen.getByText('Acme Corp (acme). Quotas cap what this tenant can consume. Usage bars compare current use with the limit.')).toBeTruthy();
    expect(await screen.findByRole('meter', { name: 'Concurrent runs (4 / 10)' })).toBeTruthy();
    expect(screen.getByRole('meter', { name: 'Storage (100 MB / 500 MB)' }).getAttribute('aria-valuenow')).toBe('20');
    expect(screen.getByText('memory enabled')).toBeTruthy();
    expect(screen.getByText('Documents indexed: 3. Tokens today are compared with the largest single-run limit for scale only.')).toBeTruthy();
  });

  it('shows quota fields prefilled from the tenant', async () => {
    mockFetch([[...TENANT_ROUTE], [...USAGE_ROUTE]]);
    renderWithProviders(<TenantPage />, { user: ADMIN_USER });
    const field = (await screen.findByLabelText('Max concurrent runs')) as HTMLInputElement;
    expect(field.value).toBe('10');
    expect((screen.getByLabelText('Max connectors') as HTMLInputElement).value).toBe('5');
  });

  it('saves edited quotas and refreshes usage', async () => {
    const http = mockFetch([
      [...TENANT_ROUTE],
      [...USAGE_ROUTE],
      ['PUT', '/v1/tenants/current/quotas', (call) => reply(call.body as object)],
    ]);
    renderWithProviders(<TenantPage />, { user: ADMIN_USER });
    const field = await screen.findByLabelText('Requests per minute');
    fireEvent.change(field, { target: { value: '300' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save quotas' }));

    expect(await screen.findByText('Quotas saved')).toBeTruthy();
    expect(http.to('PUT', '/v1/tenants/current/quotas')[0].body).toEqual({ ...TENANT.quotas, requests_per_minute: 300 });
    await waitFor(() => expect(http.to('GET', '/v1/tenants/current/usage')).toHaveLength(2));
  });

  it('shows a save error inside the quota card', async () => {
    mockFetch([
      [...TENANT_ROUTE],
      [...USAGE_ROUTE],
      ['PUT', '/v1/tenants/current/quotas', reply({ code: 'validation', message: 'Storage limit too low', trace_id: 'tr-q' }, 422)],
    ]);
    renderWithProviders(<TenantPage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'Save quotas' }));
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain('Storage limit too low');
    expect(within(alert.parentElement as HTMLElement).getByLabelText('Max storage (MB)')).toBeTruthy();
  });

  it('flags a bar as warning when usage is above 80 percent of its limit', async () => {
    mockFetch([
      ['GET', '/v1/tenants/current', reply(TENANT)],
      ['GET', '/v1/tenants/current/usage', reply({ ...TENANT_USAGE, concurrent_runs: 9 })],
    ]);
    renderWithProviders(<TenantPage />, { user: ADMIN_USER });
    const meter = await screen.findByRole('meter', { name: 'Concurrent runs (9 / 10)' });
    expect(meter.getAttribute('aria-valuenow')).toBe('90');
    expect(meter.parentElement?.querySelector('.bar-fill')?.className).toBe('bar-fill bar-warn');
  });

  it('shows the usage error with retry while the quotas still load', async () => {
    const http = mockFetch([
      [...TENANT_ROUTE],
      ['GET', '/v1/tenants/current/usage', reply({ code: 'internal', message: 'Usage store slow', trace_id: 'tr-u' }, 500)],
    ]);
    renderWithProviders(<TenantPage />, { user: ADMIN_USER });
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain('Usage store slow');
    fireEvent.click(within(alert).getByRole('button', { name: 'Retry' }));
    await waitFor(() => expect(http.to('GET', '/v1/tenants/current/usage')).toHaveLength(2));
  });

  it('shows not-permitted when the user cannot manage tenants', async () => {
    mockFetch([['GET', '/v1/tenants/current', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)], [...USAGE_ROUTE]]);
    renderWithProviders(<TenantPage />, { user: BUSINESS_USER });
    expect(await screen.findByText('Not permitted')).toBeTruthy();
  });

  it('shows the tenant load error with retry', async () => {
    mockFetch([['GET', '/v1/tenants/current', reply({ code: 'internal', message: 'Tenant store offline', trace_id: 't' }, 500)], [...USAGE_ROUTE]]);
    renderWithProviders(<TenantPage />, { user: ADMIN_USER });
    expect((await screen.findByRole('alert')).textContent).toContain('Tenant store offline');
  });
});

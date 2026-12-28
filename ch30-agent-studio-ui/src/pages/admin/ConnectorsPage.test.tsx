import { fireEvent, screen, waitFor } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { ConnectorsPage } from './ConnectorsPage';
import { mockFetch, reply } from '../../test/fetchMock';
import { ADMIN_USER, BUSINESS_USER, makeCollection, makeConnector } from '../../test/fixtures';
import { renderWithProviders } from '../../test/render';

const COLLECTIONS = ['GET', '/v1/knowledge/collections', reply({ items: [makeCollection()], next_cursor: null })] as const;

describe('ConnectorsPage', () => {
  it('lists connectors with their endpoint, health and last sync', async () => {
    mockFetch([
      ['GET', '/v1/connectors', reply({ items: [makeConnector(), makeConnector({ id: 'conn-2', name: 'Ticketing', status: 'enabled', last_health: { ok: false, checked_at: '2026-05-01T10:00:00Z', message: 'timeout' }, last_sync: { at: '2026-05-01T10:00:00Z', items_ingested: 12, cursor: null } })], next_cursor: null })],
      [...COLLECTIONS],
    ]);
    renderWithProviders(<ConnectorsPage />, { user: ADMIN_USER });
    expect(await screen.findByText('CRM records')).toBeTruthy();
    expect(screen.getAllByText('https://records.example.com/items')).toHaveLength(2);
    expect(screen.getAllByText(/health: not tested/).length).toBeGreaterThan(0);
    expect(screen.getByText(/health: failing · timeout/)).toBeTruthy();
    expect(screen.getByText(/\(12 items\)/)).toBeTruthy();
    expect(screen.getByText('configured')).toBeTruthy();
  });

  it('runs a connector health test and reports completion', async () => {
    const http = mockFetch([
      ['GET', '/v1/connectors', reply({ items: [makeConnector()], next_cursor: null })],
      [...COLLECTIONS],
      ['POST', '/v1/connectors/conn-1/test', reply(makeConnector({ status: 'enabled' }))],
    ]);
    renderWithProviders(<ConnectorsPage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'Test' }));
    expect(await screen.findByText('CRM records: test done')).toBeTruthy();
    expect(http.to('POST', '/v1/connectors/conn-1/test')).toHaveLength(1);
  });

  it('enables a connector and disables it again', async () => {
    const http = mockFetch([
      ['GET', '/v1/connectors', reply({ items: [makeConnector()], next_cursor: null })],
      [...COLLECTIONS],
      ['POST', '/v1/connectors/conn-1/enable', reply(makeConnector({ status: 'enabled' }))],
      ['POST', '/v1/connectors/conn-1/disable', reply(makeConnector({ status: 'disabled' }))],
    ]);
    renderWithProviders(<ConnectorsPage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'Enable' }));
    expect(await screen.findByText('CRM records: enable done')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Disable' }));
    expect(await screen.findByText('CRM records: disable done')).toBeTruthy();
    expect(http.to('POST', '/v1/connectors/conn-1/disable')).toHaveLength(1);
  });

  it('syncs an enabled connector and reports how many items were ingested', async () => {
    const http = mockFetch([
      ['GET', '/v1/connectors', reply({ items: [makeConnector({ status: 'enabled' })], next_cursor: null })],
      [...COLLECTIONS],
      ['POST', '/v1/connectors/conn-1/sync', reply({ connector: makeConnector({ status: 'enabled' }), items_ingested: 5, cursor: 'c-5' })],
    ]);
    renderWithProviders(<ConnectorsPage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'Sync now' }));
    expect(await screen.findByText('CRM records: ingested 5 item(s)')).toBeTruthy();
    expect(http.to('POST', '/v1/connectors/conn-1/sync')).toHaveLength(1);
  });

  it('keeps sync disabled until the connector is enabled', async () => {
    mockFetch([
      ['GET', '/v1/connectors', reply({ items: [makeConnector()], next_cursor: null })],
      [...COLLECTIONS],
    ]);
    renderWithProviders(<ConnectorsPage />, { user: ADMIN_USER });
    expect((await screen.findByRole('button', { name: 'Sync now' })).hasAttribute('disabled')).toBe(true);
  });

  it('reports a failed action with the server message', async () => {
    mockFetch([
      ['GET', '/v1/connectors', reply({ items: [makeConnector()], next_cursor: null })],
      [...COLLECTIONS],
      ['POST', '/v1/connectors/conn-1/test', reply({ code: 'blocked', message: 'Host not allowlisted', trace_id: 't' }, 403)],
    ]);
    renderWithProviders(<ConnectorsPage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'Test' }));
    expect(await screen.findByText('Host not allowlisted')).toBeTruthy();
  });

  it('creates an HTTP JSON connector with an allowlist into the chosen collection', async () => {
    const http = mockFetch([
      ['GET', '/v1/connectors', reply({ items: [], next_cursor: null })],
      [...COLLECTIONS],
      ['POST', '/v1/connectors', reply(makeConnector({ id: 'conn-new', name: 'Billing' }), 201)],
    ]);
    renderWithProviders(<ConnectorsPage />, { user: ADMIN_USER });
    expect(await screen.findByText('No connectors')).toBeTruthy();
    const create = screen.getByRole('button', { name: 'Create connector' });
    expect(create.hasAttribute('disabled')).toBe(true);

    fireEvent.change(screen.getByLabelText('Name'), { target: { value: ' Billing ' } });
    fireEvent.change(screen.getByLabelText('Base URL'), { target: { value: 'https://billing.example.com' } });
    fireEvent.change(screen.getByLabelText('Path'), { target: { value: '/invoices ' } });
    fireEvent.change(screen.getByLabelText('Allowlisted hosts (comma separated)'), { target: { value: 'billing.example.com, , api.example.com' } });
    fireEvent.change(screen.getByLabelText('Target collection'), { target: { value: 'col-1' } });
    fireEvent.click(create);

    expect(await screen.findByText('Connector created')).toBeTruthy();
    expect(http.to('POST', '/v1/connectors')[0].body).toEqual({
      name: 'Billing',
      kind: 'http_json',
      config: {
        base_url: 'https://billing.example.com',
        path: '/invoices',
        allowlisted_hosts: ['billing.example.com', 'api.example.com'],
      },
      collection_id: 'col-1',
    });
    await waitFor(() => expect(http.to('GET', '/v1/connectors')).toHaveLength(2));
  });

  it('reports a create failure as a toast', async () => {
    mockFetch([
      ['GET', '/v1/connectors', reply({ items: [], next_cursor: null })],
      [...COLLECTIONS],
      ['POST', '/v1/connectors', reply({ code: 'validation', message: 'Base URL must be https', trace_id: 't' }, 422)],
    ]);
    renderWithProviders(<ConnectorsPage />, { user: ADMIN_USER });
    await screen.findByText('No connectors');
    fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'Bad' } });
    fireEvent.change(screen.getByLabelText('Base URL'), { target: { value: 'http://x' } });
    fireEvent.change(screen.getByLabelText('Target collection'), { target: { value: 'col-1' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create connector' }));
    expect(await screen.findByText('Base URL must be https')).toBeTruthy();
  });

  it('shows not-permitted when the user cannot manage connectors', async () => {
    mockFetch([['GET', '/v1/connectors', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)], [...COLLECTIONS]]);
    renderWithProviders(<ConnectorsPage />, { user: BUSINESS_USER });
    expect(await screen.findByText('Not permitted')).toBeTruthy();
  });
});

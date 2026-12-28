import { fireEvent, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AuditPage } from './AuditPage';
import { mockFetch, reply } from '../../test/fetchMock';
import { ADMIN_USER, makeAudit, READER_USER } from '../../test/fixtures';
import { renderWithProviders } from '../../test/render';

afterEach(() => {
  vi.restoreAllMocks();
});

describe('AuditPage', () => {
  it('lists audit events with actor, action, resource and trace id', async () => {
    mockFetch([['GET', '/v1/governance/audit', reply({ items: [makeAudit()], next_cursor: null })]]);
    renderWithProviders(<AuditPage />, { user: ADMIN_USER });
    expect(await screen.findByText('agent.publish')).toBeTruthy();
    expect(screen.getByText('u-alice')).toBeTruthy();
    expect(screen.getByText('trace-audit-1')).toBeTruthy();
    expect(screen.getByText('agent-1')).toBeTruthy();
  });

  it('exports the audit log as a dated CSV download', async () => {
    const createUrl = vi.fn(() => 'blob:csv-1');
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: createUrl, revokeObjectURL: vi.fn() }));
    let downloadName = '';
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      downloadName = this.download;
    });
    const http = mockFetch([
      ['GET', '/v1/governance/audit', reply({ items: [makeAudit()], next_cursor: null })],
      ['GET', '/v1/governance/audit/export', reply('id,action\naud-1,agent.publish', 200, { 'content-type': 'text/csv' })],
    ]);
    renderWithProviders(<AuditPage />, { user: ADMIN_USER });
    await screen.findByText('agent.publish');
    fireEvent.click(screen.getByRole('button', { name: /Export CSV/ }));

    expect(await screen.findByRole('button', { name: /Export CSV/ })).toBeTruthy();
    expect(downloadName).toMatch(/^audit-\d{4}-\d{2}-\d{2}\.csv$/);
    expect(createUrl).toHaveBeenCalledTimes(1);
    expect(http.to('GET', '/v1/governance/audit/export')).toHaveLength(1);
  });

  it('reports a failed export as a toast', async () => {
    mockFetch([
      ['GET', '/v1/governance/audit', reply({ items: [makeAudit()], next_cursor: null })],
      ['GET', '/v1/governance/audit/export', reply({ code: 'forbidden', message: 'Export needs approval', trace_id: 't' }, 403)],
    ]);
    renderWithProviders(<AuditPage />, { user: ADMIN_USER });
    await screen.findByText('agent.publish');
    fireEvent.click(screen.getByRole('button', { name: /Export CSV/ }));
    expect(await screen.findByText('Export needs approval')).toBeTruthy();
  });

  it('shows the empty state when there are no events', async () => {
    mockFetch([['GET', '/v1/governance/audit', reply({ items: [], next_cursor: null })]]);
    renderWithProviders(<AuditPage />, { user: ADMIN_USER });
    expect(await screen.findByText('No audit events')).toBeTruthy();
  });

  it('loads more events with the cursor', async () => {
    const http = mockFetch([
      ['GET', '/v1/governance/audit', (call) => (call.query.get('cursor') ? reply({ items: [makeAudit({ id: 'aud-2', action: 'policy.update' })], next_cursor: null }) : reply({ items: [makeAudit()], next_cursor: 'a2' }))],
    ]);
    renderWithProviders(<AuditPage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'Load more' }));
    expect(await screen.findByText('policy.update')).toBeTruthy();
    expect(http.to('GET', '/v1/governance/audit')[1].query.get('cursor')).toBe('a2');
  });

  it('shows not-permitted when the audit log is forbidden', async () => {
    mockFetch([['GET', '/v1/governance/audit', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)]]);
    renderWithProviders(<AuditPage />, { user: READER_USER });
    expect(await screen.findByText('Not permitted')).toBeTruthy();
    expect(screen.getByText(/"governance:read" permission/)).toBeTruthy();
  });

  it('shows the list error with retry', async () => {
    mockFetch([['GET', '/v1/governance/audit', reply({ code: 'internal', message: 'Audit store lag', trace_id: 't' }, 500)]]);
    renderWithProviders(<AuditPage />, { user: ADMIN_USER });
    expect((await screen.findByRole('alert')).textContent).toContain('Audit store lag');
  });
});

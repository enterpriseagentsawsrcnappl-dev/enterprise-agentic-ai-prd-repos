import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { act } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApprovalsPage } from './ApprovalsPage';
import { mockFetch, reply } from '../../test/fetchMock';
import { ADMIN_USER, BUSINESS_USER, makeApproval, READER_USER } from '../../test/fixtures';
import { renderWithProviders } from '../../test/render';

afterEach(() => {
  vi.useRealTimers();
});

describe('ApprovalsPage', () => {
  it('lists pending approvals with the tool, risk, requester, run link and arguments', async () => {
    mockFetch([['GET', '/v1/approvals', reply({ items: [makeApproval({ expires_at: '2026-05-02T00:00:00Z' })], next_cursor: null })]]);
    renderWithProviders(<ApprovalsPage />, { user: ADMIN_USER });
    expect(await screen.findByText('refund_payment')).toBeTruthy();
    expect(screen.getByText('risk: financial')).toBeTruthy();
    expect(screen.getByText('requested by agent-1')).toBeTruthy();
    expect(screen.getByRole('link', { name: 'run-abcd' }).getAttribute('href')).toBe('/runs/run-abcdef123456');
    expect(screen.getByText(/"amount": 42/)).toBeTruthy();
    expect(screen.getByText(/expires/)).toBeTruthy();
  });

  it('requests only pending approvals with a limit of 50', async () => {
    const http = mockFetch([['GET', '/v1/approvals', reply({ items: [], next_cursor: null })]]);
    renderWithProviders(<ApprovalsPage />, { user: ADMIN_USER });
    await screen.findByText('Nothing waiting');
    const [call] = http.to('GET', '/v1/approvals');
    expect(call.query.get('status')).toBe('pending');
    expect(call.query.get('limit')).toBe('50');
  });

  it('approves a tool call with the reason typed by the reviewer', async () => {
    const http = mockFetch([
      ['GET', '/v1/approvals', reply({ items: [makeApproval()], next_cursor: null })],
      ['POST', '/v1/approvals/appr-1/decision', reply(makeApproval({ status: 'approved' }))],
    ]);
    renderWithProviders(<ApprovalsPage />, { user: ADMIN_USER });
    await screen.findByText('refund_payment');
    fireEvent.change(screen.getByLabelText('Reason (optional)'), { target: { value: 'Within limit' } });
    fireEvent.click(screen.getByRole('button', { name: /Approve/ }));

    expect(await screen.findByText('refund_payment: approved')).toBeTruthy();
    expect(http.to('POST', '/v1/approvals/appr-1/decision')[0].body).toEqual({ decision: 'approve', reason: 'Within limit' });
  });

  it('rejects a tool call and sends no reason when the field is blank', async () => {
    const http = mockFetch([
      ['GET', '/v1/approvals', reply({ items: [makeApproval()], next_cursor: null })],
      ['POST', '/v1/approvals/appr-1/decision', reply(makeApproval({ status: 'rejected' }))],
    ]);
    renderWithProviders(<ApprovalsPage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: /Reject/ }));
    expect(await screen.findByText('refund_payment: rejected')).toBeTruthy();
    expect(http.to('POST', '/v1/approvals/appr-1/decision')[0].body).toEqual({ decision: 'reject' });
  });

  it('shows the decision error inline when the call fails', async () => {
    mockFetch([
      ['GET', '/v1/approvals', reply({ items: [makeApproval()], next_cursor: null })],
      ['POST', '/v1/approvals/appr-1/decision', reply({ code: 'expired', message: 'Approval expired', trace_id: 'tr-app' }, 409)],
    ]);
    renderWithProviders(<ApprovalsPage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: /Approve/ }));
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain('Approval expired');
    expect(alert.textContent).toContain('tr-app');
  });

  it('explains that viewers cannot decide approvals', async () => {
    mockFetch([['GET', '/v1/approvals', reply({ items: [makeApproval()], next_cursor: null })]]);
    renderWithProviders(<ApprovalsPage />, { user: READER_USER });
    expect(await screen.findByText('You can view approvals but not decide them.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: /Approve/ })).toBeNull();
  });

  it('shows the empty state when nothing is waiting', async () => {
    mockFetch([['GET', '/v1/approvals', reply({ items: [], next_cursor: null })]]);
    renderWithProviders(<ApprovalsPage />, { user: BUSINESS_USER });
    expect(await screen.findByText('Nothing waiting')).toBeTruthy();
  });

  it('shows not-permitted when the approvals endpoint is forbidden', async () => {
    mockFetch([['GET', '/v1/approvals', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)]]);
    renderWithProviders(<ApprovalsPage />, { user: READER_USER });
    expect(await screen.findByText('Not permitted')).toBeTruthy();
  });

  it('shows the load error with retry when the list cannot be fetched', async () => {
    const http = mockFetch([['GET', '/v1/approvals', reply({ code: 'internal', message: 'Queue down', trace_id: 't' }, 500)]]);
    renderWithProviders(<ApprovalsPage />, { user: ADMIN_USER });
    const alert = await screen.findByRole('alert');
    fireEvent.click(within(alert).getByRole('button', { name: 'Retry' }));
    await waitFor(() => expect(http.to('GET', '/v1/approvals')).toHaveLength(2));
  });

  it('refreshes the list every five seconds while visible', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
    const http = mockFetch([['GET', '/v1/approvals', reply({ items: [], next_cursor: null })]]);
    renderWithProviders(<ApprovalsPage />, { user: ADMIN_USER });
    await screen.findByText('Nothing waiting');
    await act(async () => {
      vi.advanceTimersByTime(5000);
    });
    await waitFor(() => expect(http.to('GET', '/v1/approvals')).toHaveLength(2));
  });
});

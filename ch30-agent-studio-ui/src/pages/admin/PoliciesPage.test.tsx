import { fireEvent, screen, waitFor } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { PoliciesPage } from './PoliciesPage';
import { mockFetch, reply, type Routes } from '../../test/fetchMock';
import { ADMIN_USER, makeDecision, POLICY_BUNDLE } from '../../test/fixtures';
import { renderWithProviders } from '../../test/render';

function policyRoutes(extra: Routes = []) {
  return [
    ['GET', '/v1/policies', reply(POLICY_BUNDLE)],
    ['GET', '/v1/policies/decisions', reply({ items: [makeDecision(), makeDecision({ id: 'dec-2', decision: 'deny', reason: 'financial needs approval' })], next_cursor: null })],
    ...extra,
  ] as Routes;
}

describe('PoliciesPage', () => {
  it('shows the OPA bundle, its backend status, rule count and rule table', async () => {
    mockFetch(policyRoutes());
    renderWithProviders(<PoliciesPage />, { user: ADMIN_USER });
    expect(await screen.findByText('platform-authz')).toBeTruthy();
    expect(screen.getByText('version 2026.05 · engine opa')).toBeTruthy();
    expect(screen.getByText('available')).toBeTruthy();
    expect(screen.getByText('deny-financial-without-approval')).toBeTruthy();
    expect(screen.getByText('Financial tools need approval')).toBeTruthy();
  });

  it('lists recent decisions with their outcome and reason', async () => {
    mockFetch(policyRoutes());
    renderWithProviders(<PoliciesPage />, { user: ADMIN_USER });
    expect(await screen.findByText('financial needs approval')).toBeTruthy();
    expect(screen.getByText('read only')).toBeTruthy();
    const pills = document.querySelectorAll('td [data-status="allow"]');
    expect(pills.length).toBeGreaterThan(0);
    expect(document.querySelector('td [data-status="deny"]')).not.toBeNull();
  });

  it('simulates a request and shows the decision, version, explanation and reasons', async () => {
    const http = mockFetch(
      policyRoutes([
        [
          'POST',
          '/v1/policies/simulate',
          reply({ decision: 'deny', policy_version: '2026.05', reasons: ['financial risk', 'no approval'], explanation: 'Blocked without approval.' }),
        ],
      ]),
    );
    renderWithProviders(<PoliciesPage />, { user: ADMIN_USER });
    await screen.findByText('platform-authz');
    fireEvent.change(screen.getByLabelText('Subject roles (comma separated)'), { target: { value: ' agent_developer , sre ,' } });
    fireEvent.click(screen.getByRole('button', { name: 'Simulate' }));

    expect(await screen.findByText('Blocked without approval.')).toBeTruthy();
    expect(screen.getByText('policy version 2026.05')).toBeTruthy();
    expect(screen.getByText('DENY')).toBeTruthy();
    expect(screen.getByText('no approval')).toBeTruthy();
    expect(http.to('POST', '/v1/policies/simulate')[0].body).toEqual({
      subject_roles: ['agent_developer', 'sre'],
      action: 'tool:invoke',
      resource: 'tool:refund_payment',
      risk: 'financial',
    });
  });

  it('sends no risk when the simulator risk is set to none', async () => {
    const http = mockFetch(
      policyRoutes([['POST', '/v1/policies/simulate', reply({ decision: 'allow', policy_version: '1', reasons: [], explanation: 'ok' })]]),
    );
    renderWithProviders(<PoliciesPage />, { user: ADMIN_USER });
    await screen.findByText('platform-authz');
    fireEvent.change(screen.getByLabelText('Risk'), { target: { value: '' } });
    fireEvent.click(screen.getByRole('button', { name: 'Simulate' }));
    await waitFor(() => expect(http.to('POST', '/v1/policies/simulate')).toHaveLength(1));
    expect((http.to('POST', '/v1/policies/simulate')[0].body as Record<string, unknown>).risk).toBeUndefined();
  });

  it('reports a failed simulation inline and as a toast', async () => {
    mockFetch(policyRoutes([['POST', '/v1/policies/simulate', reply({ code: 'opa_down', message: 'OPA is unreachable', trace_id: 'tr-opa' }, 503)]]));
    renderWithProviders(<PoliciesPage />, { user: ADMIN_USER });
    await screen.findByText('platform-authz');
    fireEvent.click(screen.getByRole('button', { name: 'Simulate' }));
    expect((await screen.findByRole('alert')).textContent).toContain('OPA is unreachable');
    expect(await screen.findByText('Simulation failed')).toBeTruthy();
  });

  it('shows an empty rules message when the bundle has no rules', async () => {
    mockFetch([
      ['GET', '/v1/policies', reply({ ...POLICY_BUNDLE, rules: [], backend_status: 'unavailable' })],
      ['GET', '/v1/policies/decisions', reply({ items: [], next_cursor: null })],
    ]);
    renderWithProviders(<PoliciesPage />, { user: ADMIN_USER });
    expect(await screen.findByText('No rules loaded')).toBeTruthy();
    expect(screen.getByText('unavailable')).toBeTruthy();
    expect(screen.getByText('No decisions yet')).toBeTruthy();
  });

  it('loads more decisions with the cursor', async () => {
    const http = mockFetch([
      ['GET', '/v1/policies', reply(POLICY_BUNDLE)],
      [
        'GET',
        '/v1/policies/decisions',
        (call) => (call.query.get('cursor') ? reply({ items: [makeDecision({ id: 'dec-old', reason: 'older record' })], next_cursor: null }) : reply({ items: [makeDecision()], next_cursor: 'p2' })),
      ],
    ]);
    renderWithProviders(<PoliciesPage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'Load more' }));
    expect(await screen.findByText('older record')).toBeTruthy();
    expect(http.to('GET', '/v1/policies/decisions')[1].query.get('cursor')).toBe('p2');
  });

  it('shows not-permitted when the policy bundle is forbidden', async () => {
    mockFetch([
      ['GET', '/v1/policies', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)],
      ['GET', '/v1/policies/decisions', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)],
    ]);
    renderWithProviders(<PoliciesPage />, { user: ADMIN_USER });
    expect((await screen.findAllByText('Not permitted')).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/"policies:read" permission/).length).toBeGreaterThan(0);
  });
});

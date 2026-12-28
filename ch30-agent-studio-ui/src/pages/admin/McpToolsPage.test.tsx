import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { McpToolsPage } from './McpToolsPage';
import { mockFetch, reply } from '../../test/fetchMock';
import { ADMIN_USER, makeInvocation, makeTool, READER_USER } from '../../test/fixtures';
import { renderWithProviders } from '../../test/render';

describe('McpToolsPage', () => {
  it('lists the tool registry with server, transport, risk, trust and timeout', async () => {
    mockFetch([
      ['GET', '/v1/tools', reply({ items: [makeTool(), makeTool({ name: 'refund_payment', risk: 'financial', enabled: false })], next_cursor: null })],
      ['GET', '/v1/tools/invocations', reply({ items: [], next_cursor: null })],
    ]);
    renderWithProviders(<McpToolsPage />, { user: ADMIN_USER });
    expect(await screen.findByText('search_docs')).toBeTruthy();
    expect(screen.getAllByText('knowledge-mcp')).toHaveLength(2);
    expect(screen.getAllByText('in_process')).toHaveLength(2);
    expect(screen.getByText('financial')).toBeTruthy();
    expect(screen.getAllByText('2.50 s')).toHaveLength(2);
    expect(screen.getByText('disabled')).toBeTruthy();
    expect(screen.getByText('No invocations recorded yet.')).toBeTruthy();
  });

  it('enables or disables a tool and refreshes the registry', async () => {
    const http = mockFetch([
      ['GET', '/v1/tools', reply({ items: [makeTool(), makeTool({ name: 'refund_payment', enabled: false })], next_cursor: null })],
      ['GET', '/v1/tools/invocations', reply({ items: [], next_cursor: null })],
      ['POST', '/v1/tools/search_docs/disable', reply(makeTool({ enabled: false }))],
      ['POST', '/v1/tools/refund_payment/enable', reply(makeTool({ name: 'refund_payment', enabled: true }))],
    ]);
    renderWithProviders(<McpToolsPage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'Disable' }));
    expect(await screen.findByText('search_docs disabled')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Enable' }));
    expect(await screen.findByText('refund_payment enabled')).toBeTruthy();
    expect(http.to('POST', '/v1/tools/refund_payment/enable')).toHaveLength(1);
    await waitFor(() => expect(http.to('GET', '/v1/tools')).toHaveLength(3));
  });

  it('reports a failed toggle as a toast', async () => {
    mockFetch([
      ['GET', '/v1/tools', reply({ items: [makeTool()], next_cursor: null })],
      ['GET', '/v1/tools/invocations', reply({ items: [], next_cursor: null })],
      ['POST', '/v1/tools/search_docs/disable', reply({ code: 'conflict', message: 'Tool in use by a run', trace_id: 't' }, 409)],
    ]);
    renderWithProviders(<McpToolsPage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'Disable' }));
    expect(await screen.findByText('Tool in use by a run')).toBeTruthy();
  });

  it('hides toggles from a user without tools:manage', async () => {
    mockFetch([
      ['GET', '/v1/tools', reply({ items: [makeTool()], next_cursor: null })],
      ['GET', '/v1/tools/invocations', reply({ items: [], next_cursor: null })],
    ]);
    renderWithProviders(<McpToolsPage />, { user: { ...READER_USER, permissions: ['tools:read'] } });
    expect(await screen.findByText('search_docs')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Disable' })).toBeNull();
  });

  it('maps invocation outcomes to readable status labels', async () => {
    mockFetch([
      ['GET', '/v1/tools', reply({ items: [makeTool()], next_cursor: null })],
      [
        'GET',
        '/v1/tools/invocations',
        reply({
          items: [
            makeInvocation({ id: 'i1', status: 'succeeded' }),
            makeInvocation({ id: 'i2', status: 'denied', duration_ms: 3 }),
            makeInvocation({ id: 'i3', status: 'approval_required' }),
            makeInvocation({ id: 'i4', status: 'timeout' }),
          ],
          next_cursor: null,
        }),
      ],
    ]);
    renderWithProviders(<McpToolsPage />, { user: ADMIN_USER });
    const list = (await screen.findByText('succeeded')).closest('ul') as HTMLElement;
    const rows = within(list).getAllByRole('listitem');
    expect(rows).toHaveLength(4);
    expect(rows[1].querySelector('[data-status="deny"]')?.textContent).toBe('denied');
    expect(rows[2].querySelector('[data-status="pending"]')?.textContent).toBe('approval required');
    expect(rows[3].querySelector('[data-status="error"]')?.textContent).toBe('timeout');
  });

  it('shows the registry empty state and not-permitted state', async () => {
    mockFetch([
      ['GET', '/v1/tools', reply({ items: [], next_cursor: null })],
      ['GET', '/v1/tools/invocations', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)],
    ]);
    renderWithProviders(<McpToolsPage />, { user: ADMIN_USER });
    expect(await screen.findByText('No tools registered')).toBeTruthy();
    expect(await screen.findByText('Not permitted')).toBeTruthy();
  });

  it('shows not-permitted for the registry when tools are forbidden', async () => {
    mockFetch([
      ['GET', '/v1/tools', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)],
      ['GET', '/v1/tools/invocations', reply({ items: [], next_cursor: null })],
    ]);
    renderWithProviders(<McpToolsPage />, { user: READER_USER });
    expect(await screen.findByText(/"tools:read" permission/)).toBeTruthy();
  });
});

import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { RunTimelinePage } from './RunTimelinePage';
import { mockFetch, reply } from '../../test/fetchMock';
import { ADMIN_USER, makeRun, READER_USER } from '../../test/fixtures';
import { renderWithProviders } from '../../test/render';

describe('RunTimelinePage', () => {
  it('lists runs with a short id link, agent, status, latency, cost and tool count', async () => {
    mockFetch([['GET', '/v1/runs', reply({ items: [makeRun(), makeRun({ id: 'run-ffff0000aaaa', agent_name: 'Ticket Triage', status: 'failed' })], next_cursor: null })]]);
    renderWithProviders(<RunTimelinePage />, { user: ADMIN_USER });
    expect(await screen.findByRole('link', { name: 'run-abcd' })).toBeTruthy();
    expect(screen.getByRole('link', { name: 'run-abcd' }).getAttribute('href')).toBe('/runs/run-abcdef123456');
    expect(screen.getByText('Ticket Triage')).toBeTruthy();
    expect(within(screen.getByRole('table')).getByText('failed')).toBeTruthy();
    expect(screen.getAllByText('850 ms')).toHaveLength(2);
    expect(screen.getAllByText('$0.0123')).toHaveLength(2);
  });

  it('filters by status by asking the API for that status only', async () => {
    const http = mockFetch([['GET', '/v1/runs', reply({ items: [makeRun()], next_cursor: null })]]);
    renderWithProviders(<RunTimelinePage />, { user: ADMIN_USER });
    await screen.findByRole('link', { name: 'run-abcd' });
    expect(http.to('GET', '/v1/runs')[0].query.has('status')).toBe(false);

    fireEvent.change(screen.getByLabelText('Status'), { target: { value: 'waiting_approval' } });
    await waitFor(() => expect(http.to('GET', '/v1/runs')).toHaveLength(2));
    expect(http.to('GET', '/v1/runs')[1].query.get('status')).toBe('waiting_approval');
  });

  it('shows the empty state when no runs match the filter', async () => {
    mockFetch([['GET', '/v1/runs', reply({ items: [], next_cursor: null })]]);
    renderWithProviders(<RunTimelinePage />, { user: ADMIN_USER });
    expect(await screen.findByText('No runs match')).toBeTruthy();
  });

  it('loads more runs with the cursor from the previous page', async () => {
    const http = mockFetch([
      ['GET', '/v1/runs', (call) => (call.query.get('cursor') ? reply({ items: [makeRun({ id: 'run-second-page' })], next_cursor: null }) : reply({ items: [makeRun()], next_cursor: 'cur-2' }))],
    ]);
    renderWithProviders(<RunTimelinePage />, { user: ADMIN_USER });
    await screen.findByRole('link', { name: 'run-abcd' });
    fireEvent.click(screen.getByRole('button', { name: 'Load more' }));
    expect(await screen.findByRole('link', { name: 'run-seco' })).toBeTruthy();
    expect(http.to('GET', '/v1/runs')[1].query.get('cursor')).toBe('cur-2');
  });

  it('shows an error with retry and reloads from the first page', async () => {
    const http = mockFetch([['GET', '/v1/runs', reply({ code: 'internal', message: 'Store unavailable', trace_id: 'tr-runs' }, 500)]]);
    renderWithProviders(<RunTimelinePage />, { user: ADMIN_USER });
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain('Store unavailable');
    fireEvent.click(within(alert).getByRole('button', { name: 'Retry' }));
    await waitFor(() => expect(http.to('GET', '/v1/runs')).toHaveLength(2));
  });

  it('shows not-permitted for a user without run access', async () => {
    mockFetch([['GET', '/v1/runs', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)]]);
    renderWithProviders(<RunTimelinePage />, { user: READER_USER });
    expect(await screen.findByText('Not permitted')).toBeTruthy();
  });
});

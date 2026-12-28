import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { DashboardPage } from './DashboardPage';
import { mockFetch, reply } from '../../test/fetchMock';
import { ADMIN_USER, BUSINESS_USER, makeObservability, makeRun, READER_USER } from '../../test/fixtures';
import { renderWithProviders } from '../../test/render';

describe('DashboardPage', () => {
  it('greets the user and shows the day-level KPIs from the observability summary', async () => {
    mockFetch([
      ['GET', '/v1/observability/summary', reply(makeObservability())],
      ['GET', '/v1/runs', reply({ items: [], next_cursor: null })],
    ]);
    renderWithProviders(<DashboardPage />, { user: ADMIN_USER });

    expect(screen.getByRole('heading', { name: 'Welcome, Alice Admin' })).toBeTruthy();
    expect(screen.getByText('Tenant acme')).toBeTruthy();
    expect(await screen.findByText('42')).toBeTruthy();
    expect(screen.getByText('85.7%')).toBeTruthy();
    expect(screen.getByText('2.40 s')).toBeTruthy();
    expect(screen.getByText('$0.42')).toBeTruthy();
    expect(screen.getByText('36 succeeded')).toBeTruthy();
    expect(screen.getByText('6500 tokens')).toBeTruthy();
    expect(screen.getByText('p50 640 ms')).toBeTruthy();
    expect(screen.getByText('30 tool calls')).toBeTruthy();
  });

  it('asks the API for a 24 hour window and the six most recent runs', async () => {
    const http = mockFetch([
      ['GET', '/v1/observability/summary', reply(makeObservability())],
      ['GET', '/v1/runs', reply({ items: [], next_cursor: null })],
    ]);
    renderWithProviders(<DashboardPage />, { user: ADMIN_USER });
    await waitFor(() => expect(http.to('GET', '/v1/runs')).toHaveLength(1));
    expect(http.to('GET', '/v1/observability/summary')[0].query.get('window')).toBe('24h');
    expect(http.to('GET', '/v1/runs')[0].query.get('limit')).toBe('6');
  });

  it('lists recent runs with links to their detail page', async () => {
    mockFetch([
      ['GET', '/v1/observability/summary', reply(makeObservability())],
      ['GET', '/v1/runs', reply({ items: [makeRun(), makeRun({ id: 'run-zzz', agent_name: 'Ticket Triage', status: 'failed' })], next_cursor: null })],
    ]);
    renderWithProviders(<DashboardPage />, { user: ADMIN_USER });
    const link = await screen.findByRole('link', { name: /Ticket Triage/ });
    expect(link.getAttribute('href')).toBe('/runs/run-zzz');
    expect(screen.getByText('failed')).toBeTruthy();
  });

  it('shows the empty states when there is no activity or no runs', async () => {
    mockFetch([
      ['GET', '/v1/observability/summary', reply(makeObservability({ timeseries: [] }))],
      ['GET', '/v1/runs', reply({ items: [], next_cursor: null })],
    ]);
    renderWithProviders(<DashboardPage />, { user: ADMIN_USER });
    expect(await screen.findByText('No runs yet')).toBeTruthy();
    expect(screen.getByText('No activity yet')).toBeTruthy();
  });

  it('shows an error with retry when the summary fails, and reloads when retried', async () => {
    const http = mockFetch([
      ['GET', '/v1/observability/summary', reply({ code: 'upstream', message: 'Metrics store down', trace_id: 'tr-dash' }, 503)],
      ['GET', '/v1/runs', reply({ items: [], next_cursor: null })],
    ]);
    renderWithProviders(<DashboardPage />, { user: ADMIN_USER });
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain('Metrics store down');
    expect(alert.textContent).toContain('tr-dash');
    fireEvent.click(within(alert).getByRole('button', { name: 'Retry' }));
    await waitFor(() => expect(http.to('GET', '/v1/observability/summary')).toHaveLength(2));
  });

  it('hides the activity KPIs from a user without observability access', async () => {
    mockFetch([
      ['GET', '/v1/observability/summary', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)],
      ['GET', '/v1/runs', reply({ items: [makeRun()], next_cursor: null })],
    ]);
    renderWithProviders(<DashboardPage />, { user: BUSINESS_USER });
    expect(screen.getByText('Not permitted')).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Open playground' })).toBeTruthy();
    expect(await screen.findByRole('link', { name: /Research Assistant/ })).toBeTruthy();
    expect(screen.queryByText('Success rate')).toBeNull();
  });

  it('hides the recent runs panel from a user without runs access', () => {
    mockFetch([
      ['GET', '/v1/observability/summary', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)],
      ['GET', '/v1/runs', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)],
    ]);
    renderWithProviders(<DashboardPage />, { user: { ...READER_USER, permissions: [] } });
    expect(screen.getAllByText('Not permitted')).toHaveLength(2);
    expect(screen.queryByRole('link', { name: 'Open playground' })).toBeNull();
    expect(screen.queryByRole('link', { name: 'View all' })).toBeNull();
  });
});

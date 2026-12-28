import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { ObservabilityPage } from './ObservabilityPage';
import { mockFetch, reply } from '../../test/fetchMock';
import { ADMIN_USER, makeObservability, READER_USER, TRACE } from '../../test/fixtures';
import { renderWithProviders } from '../../test/render';

describe('ObservabilityPage', () => {
  it('shows the run KPIs, per-agent and per-model bars, and the runs-per-hour chart', async () => {
    mockFetch([['GET', '/v1/observability/summary', reply(makeObservability())]]);
    renderWithProviders(<ObservabilityPage />, { user: ADMIN_USER });
    expect(await screen.findByText('42')).toBeTruthy();
    expect(screen.getByText('4 failed')).toBeTruthy();
    expect(screen.getByText('85.7%')).toBeTruthy();
    expect(screen.getByText('2.40 s')).toBeTruthy();
    expect(screen.getByText('p50 640 ms')).toBeTruthy();
    expect(screen.getByText('$0.42')).toBeTruthy();
    expect(screen.getByText('3 policy denials')).toBeTruthy();
    expect(screen.getByText('Research Assistant · 30 runs')).toBeTruthy();
    expect(screen.getByText('offline-echo · 60 calls')).toBeTruthy();
    expect(screen.getByRole('img', { name: 'Runs per hour' })).toBeTruthy();
  });

  it('requests the summary for the chosen time window', async () => {
    const http = mockFetch([['GET', '/v1/observability/summary', reply(makeObservability())]]);
    renderWithProviders(<ObservabilityPage />, { user: ADMIN_USER });
    await screen.findByText('42');
    fireEvent.change(screen.getByLabelText('Window'), { target: { value: '7d' } });
    await waitFor(() => expect(http.to('GET', '/v1/observability/summary')).toHaveLength(2));
    expect(http.to('GET', '/v1/observability/summary')[1].query.get('window')).toBe('7d');
  });

  it('shows empty messages when there are no agent runs or model calls', async () => {
    mockFetch([['GET', '/v1/observability/summary', reply(makeObservability({ by_agent: [], by_model: [], timeseries: [] }))]]);
    renderWithProviders(<ObservabilityPage />, { user: ADMIN_USER });
    expect(await screen.findByText('No agent runs')).toBeTruthy();
    expect(screen.getByText('No model calls')).toBeTruthy();
  });

  it('loads a run trace by id and draws its waterfall', async () => {
    const http = mockFetch([
      ['GET', '/v1/observability/summary', reply(makeObservability())],
      ['GET', '/v1/observability/runs/run-abcdef123456/trace', reply(TRACE)],
    ]);
    renderWithProviders(<ObservabilityPage />, { user: ADMIN_USER });
    await screen.findByText('42');
    const finder = screen.getByRole('search', { name: 'Find a run trace' });
    expect((within(finder).getByRole('button', { name: 'Load trace' }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(within(finder).getByLabelText('Run id'), { target: { value: ' run-abcdef123456 ' } });
    fireEvent.click(within(finder).getByRole('button', { name: 'Load trace' }));

    expect(await screen.findByText('trace trace-run-1 · 3 spans')).toBeTruthy();
    expect(screen.getByRole('table', { name: 'Trace waterfall' })).toBeTruthy();
    expect(http.to('GET', '/v1/observability/runs/run-abcdef123456/trace')).toHaveLength(1);
  });

  it('reports a missing or forbidden trace', async () => {
    mockFetch([
      ['GET', '/v1/observability/summary', reply(makeObservability())],
      ['GET', '/v1/observability/runs/run-missing/trace', reply({ code: 'not_found', message: 'No trace for run', trace_id: 'tr-t' }, 404)],
    ]);
    renderWithProviders(<ObservabilityPage />, { user: ADMIN_USER });
    await screen.findByText('42');
    fireEvent.change(screen.getByLabelText('Run id'), { target: { value: 'run-missing' } });
    fireEvent.click(screen.getByRole('button', { name: 'Load trace' }));
    expect(await screen.findByText('Trace not found or not permitted')).toBeTruthy();
    expect(screen.getByRole('alert').textContent).toContain('No trace for run');
  });

  it('shows not-permitted when observability is forbidden', async () => {
    mockFetch([['GET', '/v1/observability/summary', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)]]);
    renderWithProviders(<ObservabilityPage />, { user: READER_USER });
    expect(await screen.findByText('Not permitted')).toBeTruthy();
  });

  it('shows the summary error with retry', async () => {
    const http = mockFetch([['GET', '/v1/observability/summary', reply({ code: 'internal', message: 'Metrics lagging', trace_id: 't' }, 500)]]);
    renderWithProviders(<ObservabilityPage />, { user: ADMIN_USER });
    const alert = await screen.findByRole('alert');
    fireEvent.click(within(alert).getByRole('button', { name: 'Retry' }));
    await waitFor(() => expect(http.to('GET', '/v1/observability/summary')).toHaveLength(2));
  });
});

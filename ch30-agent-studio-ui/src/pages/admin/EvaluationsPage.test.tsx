import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { EvaluationsPage } from './EvaluationsPage';
import { mockFetch, reply } from '../../test/fetchMock';
import { ADMIN_USER, makeAgent, makeReport, makeSuite, READER_USER } from '../../test/fixtures';
import { renderWithProviders } from '../../test/render';

const SUITES = ['GET', '/v1/evaluations/suites', reply([makeSuite(), makeSuite({ name: 'tool-safety', description: 'Tool misuse cases', cases: 4 })])] as const;
const AGENTS = ['GET', '/v1/agents', reply({ items: [makeAgent(), makeAgent({ id: 'agent-2', name: 'Triage', version: 1 })], next_cursor: null })] as const;
const HISTORY = ['GET', '/v1/evaluations/runs', reply({ items: [], next_cursor: null })] as const;

describe('EvaluationsPage', () => {
  it('lists suites and agents and describes the selected suite', async () => {
    mockFetch([[...SUITES], [...AGENTS], [...HISTORY]]);
    renderWithProviders(<EvaluationsPage />, { user: ADMIN_USER });
    expect(await screen.findByRole('option', { name: 'rag-golden (2 cases)' })).toBeTruthy();
    expect(screen.getByText('Golden questions for the refund policy')).toBeTruthy();
    expect(screen.getByRole('option', { name: 'Triage (v1)' })).toBeTruthy();
    expect(screen.getByText('No report yet')).toBeTruthy();
    expect(screen.getByText('No evaluation runs yet.')).toBeTruthy();
  });

  it('shows the description of the suite picked in the dropdown', async () => {
    mockFetch([[...SUITES], [...AGENTS], [...HISTORY]]);
    renderWithProviders(<EvaluationsPage />, { user: ADMIN_USER });
    fireEvent.change(await screen.findByLabelText('Suite'), { target: { value: 'tool-safety' } });
    expect(screen.getByText('Tool misuse cases')).toBeTruthy();
  });

  it('runs the suite against the chosen agent, shows the gate and the case results', async () => {
    const http = mockFetch([
      [...SUITES],
      [...AGENTS],
      [...HISTORY],
      ['POST', '/v1/evaluations/runs', reply(makeReport())],
    ]);
    renderWithProviders(<EvaluationsPage />, { user: ADMIN_USER });
    await screen.findByRole('option', { name: 'Triage (v1)' });
    fireEvent.change(screen.getByLabelText('Agent'), { target: { value: 'agent-2' } });
    fireEvent.click(screen.getByRole('button', { name: 'Run evaluation' }));

    expect(await screen.findByText('Release gate FAIL')).toBeTruthy();
    expect(http.to('POST', '/v1/evaluations/runs')[0].body).toEqual({ suite: 'rag-golden', agent_id: 'agent-2' });
    expect(screen.getByText('rag-golden · agent v3 · model offline-echo · dataset v1')).toBeTruthy();
    expect(screen.getByText('Task success (min 80.0%)').closest('div')?.textContent).toContain('90.0% PASS');
    expect(screen.getByText('Tool selection (min 80.0%)').closest('div')?.textContent).toContain('75.0% FAIL');
    expect(screen.getByText('Cases (1 of 2 passed)')).toBeTruthy();
    expect(screen.getByText('Who approves?')).toBeTruthy();
  });

  it('shows a passing gate when every metric clears its threshold', async () => {
    mockFetch([
      [...SUITES],
      [...AGENTS],
      [...HISTORY],
      ['POST', '/v1/evaluations/runs', reply(makeReport({ gate_passed: true, metrics: { task_success: 1, groundedness: 1, tool_selection: 1, schema_validity: 1, safety: 1 } }))],
    ]);
    renderWithProviders(<EvaluationsPage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'Run evaluation' }));
    expect(await screen.findByText('Release gate PASS')).toBeTruthy();
    expect(screen.getAllByText('PASS').length).toBeGreaterThan(0);
    expect(screen.getByText('Task success (min 80.0%)').closest('div')?.textContent).toContain('100.0% PASS');
  });

  it('shows an error when the evaluation cannot run', async () => {
    mockFetch([
      [...SUITES],
      [...AGENTS],
      [...HISTORY],
      ['POST', '/v1/evaluations/runs', reply({ code: 'busy', message: 'Evaluator is busy', trace_id: 'tr-eval' }, 503)],
    ]);
    renderWithProviders(<EvaluationsPage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'Run evaluation' }));
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain('Evaluator is busy');
    expect(screen.getByRole('button', { name: 'Run evaluation' }).hasAttribute('disabled')).toBe(false);
  });

  it('lists past evaluation runs in the history', async () => {
    mockFetch([
      [...SUITES],
      [...AGENTS],
      ['GET', '/v1/evaluations/runs', reply({ items: [makeReport({ id: 'eval-9', gate_passed: true })], next_cursor: null })],
    ]);
    renderWithProviders(<EvaluationsPage />, { user: ADMIN_USER });
    const history = (await screen.findByText(/rag-golden · v3/)).closest('li') as HTMLElement;
    expect(within(history).getByText('PASS')).toBeTruthy();
  });

  it('loads more history with the cursor', async () => {
    const http = mockFetch([
      [...SUITES],
      [...AGENTS],
      ['GET', '/v1/evaluations/runs', (call) => (call.query.get('cursor') ? reply({ items: [makeReport({ id: 'eval-old', agent_version: 1 })], next_cursor: null }) : reply({ items: [makeReport()], next_cursor: 'e2' }))],
    ]);
    renderWithProviders(<EvaluationsPage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'Load more' }));
    expect(await screen.findByText(/rag-golden · v1/)).toBeTruthy();
    expect(http.to('GET', '/v1/evaluations/runs')[1].query.get('cursor')).toBe('e2');
  });

  it('shows not-permitted when suites are forbidden', async () => {
    mockFetch([
      ['GET', '/v1/evaluations/suites', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)],
      [...AGENTS],
      [...HISTORY],
    ]);
    renderWithProviders(<EvaluationsPage />, { user: READER_USER });
    expect(await screen.findByText('Not permitted')).toBeTruthy();
  });

  it('shows the suite load error with retry', async () => {
    const http = mockFetch([
      ['GET', '/v1/evaluations/suites', reply({ code: 'internal', message: 'Dataset missing', trace_id: 't' }, 500)],
      [...AGENTS],
      [...HISTORY],
    ]);
    renderWithProviders(<EvaluationsPage />, { user: ADMIN_USER });
    const alert = await screen.findByRole('alert');
    fireEvent.click(within(alert).getByRole('button', { name: 'Retry' }));
    await waitFor(() => expect(http.to('GET', '/v1/evaluations/suites')).toHaveLength(2));
  });
});

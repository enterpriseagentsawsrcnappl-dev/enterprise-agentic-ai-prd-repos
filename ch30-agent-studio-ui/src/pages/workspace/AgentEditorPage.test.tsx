import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { AgentEditorPage } from './AgentEditorPage';
import { mockFetch, reply, type Routes } from '../../test/fetchMock';
import { ADMIN_USER, BUSINESS_USER, makeAgent, makeTool } from '../../test/fixtures';
import { renderWithProviders } from '../../test/render';

const ROUTE = '/agents/agent-1';
const PATH = '/agents/:id';

function editorRoutes(agent = makeAgent(), tools = [makeTool(), makeTool({ name: 'refund_payment', risk: 'financial', enabled: false, trust_level: 'untrusted', description: 'Pays refunds' })]) {
  return [
    ['GET', '/v1/agents/agent-1', reply(agent)],
    ['GET', '/v1/agents/agent-1/tools', reply(tools)],
  ] as Routes;
}

describe('AgentEditorPage', () => {
  it('shows the agent header, its configuration JSON and the tools bound to it', async () => {
    mockFetch(editorRoutes());
    renderWithProviders(<AgentEditorPage />, { route: ROUTE, path: PATH, user: ADMIN_USER });

    expect(await screen.findByRole('heading', { name: 'Research Assistant' })).toBeTruthy();
    expect(screen.getByText('langgraph · research template · version 3')).toBeTruthy();
    const config = screen.getByLabelText('Configuration (JSON object)') as HTMLTextAreaElement;
    expect(JSON.parse(config.value)).toMatchObject({ max_steps: 8, tools: ['search_docs'] });
    expect(screen.getByText('Pays refunds')).toBeTruthy();
    expect(screen.getByText('enabled')).toBeTruthy();
    expect(screen.getByText('disabled')).toBeTruthy();
    expect(screen.getByText('max steps 8')).toBeTruthy();
    expect(screen.getByText('token budget 20000')).toBeTruthy();
  });

  it('loads the agent and tools for the id in the URL', async () => {
    const http = mockFetch(editorRoutes());
    renderWithProviders(<AgentEditorPage />, { route: ROUTE, path: PATH, user: ADMIN_USER });
    await screen.findByRole('heading', { name: 'Research Assistant' });
    expect(http.to('GET', '/v1/agents/agent-1')).toHaveLength(1);
    expect(http.to('GET', '/v1/agents/agent-1/tools')).toHaveLength(1);
  });

  it('saves a changed description and configuration and shows the new version', async () => {
    const http = mockFetch([
      ...editorRoutes(),
      ['PATCH', '/v1/agents/agent-1', reply(makeAgent({ version: 4, status: 'draft', description: 'Cites every claim' }))],
    ]);
    renderWithProviders(<AgentEditorPage />, { route: ROUTE, path: PATH, user: ADMIN_USER });
    await screen.findByRole('heading', { name: 'Research Assistant' });

    fireEvent.change(screen.getByLabelText('Description'), { target: { value: 'Cites every claim' } });
    fireEvent.change(screen.getByLabelText('Configuration (JSON object)'), { target: { value: '{"max_steps": 5}' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }));

    expect(await screen.findByText('Saved as version 4. Status is now draft.')).toBeTruthy();
    expect(http.to('PATCH', '/v1/agents/agent-1')[0].body).toEqual({ description: 'Cites every claim', configuration: { max_steps: 5 } });
    expect(await screen.findByText('langgraph · research template · version 4')).toBeTruthy();
  });

  it('blocks saving invalid JSON and explains the problem', async () => {
    mockFetch(editorRoutes());
    renderWithProviders(<AgentEditorPage />, { route: ROUTE, path: PATH, user: ADMIN_USER });
    await screen.findByRole('heading', { name: 'Research Assistant' });
    fireEvent.change(screen.getByLabelText('Configuration (JSON object)'), { target: { value: '{"max_steps": ' } });
    expect(screen.getByRole('alert').textContent).toMatch(/^Invalid JSON/);
    expect(screen.getByRole('button', { name: 'Save changes' }).hasAttribute('disabled')).toBe(true);
    expect(screen.getByLabelText('Configuration (JSON object)').getAttribute('aria-invalid')).toBe('true');
  });

  it('rejects configuration that is valid JSON but not an object, and empty text', async () => {
    mockFetch(editorRoutes());
    renderWithProviders(<AgentEditorPage />, { route: ROUTE, path: PATH, user: ADMIN_USER });
    await screen.findByRole('heading', { name: 'Research Assistant' });
    const config = screen.getByLabelText('Configuration (JSON object)');
    fireEvent.change(config, { target: { value: '[1, 2]' } });
    expect(screen.getByText('Configuration must be a JSON object.')).toBeTruthy();
    fireEvent.change(config, { target: { value: '   ' } });
    expect(screen.getByText(/Configuration is empty/)).toBeTruthy();
  });

  it('shows a save error from the server inside the configuration card', async () => {
    mockFetch([
      ...editorRoutes(),
      ['PATCH', '/v1/agents/agent-1', reply({ code: 'validation', message: 'max_steps too high', trace_id: 'tr-save' }, 422)],
    ]);
    renderWithProviders(<AgentEditorPage />, { route: ROUTE, path: PATH, user: ADMIN_USER });
    await screen.findByRole('heading', { name: 'Research Assistant' });
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }));
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain('max_steps too high');
    expect(alert.textContent).toContain('tr-save');
  });

  it('submits a draft for approval and shows the new status', async () => {
    const http = mockFetch([
      ...editorRoutes(makeAgent({ status: 'draft' })),
      ['POST', '/v1/agents/agent-1/submit', reply(makeAgent({ status: 'pending_approval' }))],
    ]);
    renderWithProviders(<AgentEditorPage />, { route: ROUTE, path: PATH, user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'Submit for approval' }));
    expect(await screen.findByText('Submitted for approval')).toBeTruthy();
    expect(http.to('POST', '/v1/agents/agent-1/submit')).toHaveLength(1);
    expect(await screen.findByText('pending approval')).toBeTruthy();
  });

  it('makes the form read-only for a user who cannot write agents', async () => {
    mockFetch(editorRoutes());
    renderWithProviders(<AgentEditorPage />, { route: ROUTE, path: PATH, user: BUSINESS_USER });
    await screen.findByRole('heading', { name: 'Research Assistant' });
    expect((screen.getByLabelText('Description') as HTMLTextAreaElement).disabled).toBe(true);
    expect((screen.getByLabelText('Configuration (JSON object)') as HTMLTextAreaElement).disabled).toBe(true);
    expect(screen.getByRole('button', { name: 'Save changes' }).hasAttribute('disabled')).toBe(true);
  });

  it('hides the tools table from a user without tools access', async () => {
    mockFetch([
      ['GET', '/v1/agents/agent-1', reply(makeAgent())],
      ['GET', '/v1/agents/agent-1/tools', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)],
    ]);
    renderWithProviders(<AgentEditorPage />, { route: ROUTE, path: PATH, user: BUSINESS_USER });
    expect(await screen.findByText('Not permitted')).toBeTruthy();
    expect(screen.getByText(/"tools:read" permission/)).toBeTruthy();
  });

  it('explains when no tools are bound to the agent', async () => {
    mockFetch(editorRoutes(makeAgent(), []));
    renderWithProviders(<AgentEditorPage />, { route: ROUTE, path: PATH, user: ADMIN_USER });
    expect(await screen.findByText('No tools bound')).toBeTruthy();
  });

  it('shows the load error with retry when the agent cannot be fetched', async () => {
    mockFetch([
      ['GET', '/v1/agents/agent-1', reply({ code: 'not_found', message: 'Agent not found', trace_id: 'tr-404' }, 404)],
      ['GET', '/v1/agents/agent-1/tools', reply([])],
    ]);
    renderWithProviders(<AgentEditorPage />, { route: ROUTE, path: PATH, user: ADMIN_USER });
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain('Agent not found');
    expect(within(alert).getByRole('button', { name: 'Retry' })).toBeTruthy();
  });

  it('shows not-permitted when the agent itself is forbidden', async () => {
    mockFetch([
      ['GET', '/v1/agents/agent-1', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)],
      ['GET', '/v1/agents/agent-1/tools', reply([])],
    ]);
    renderWithProviders(<AgentEditorPage />, { route: ROUTE, path: PATH, user: BUSINESS_USER });
    expect(await screen.findByText('Not permitted')).toBeTruthy();
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Research Assistant' })).toBeNull());
  });
});

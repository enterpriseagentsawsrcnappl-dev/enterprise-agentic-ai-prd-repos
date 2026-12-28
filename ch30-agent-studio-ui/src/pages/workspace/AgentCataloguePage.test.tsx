import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { AgentCataloguePage } from './AgentCataloguePage';
import { mockFetch, reply, type Routes } from '../../test/fetchMock';
import { ADMIN_USER, BUSINESS_USER, makeAgent } from '../../test/fixtures';
import { renderWithProviders } from '../../test/render';

const ACTIVE = makeAgent();
const DRAFT = makeAgent({ id: 'agent-2', name: 'Draft Bot', status: 'draft', template: 'workflow', description: '' });
const PENDING = makeAgent({ id: 'agent-3', name: 'Pending Bot', status: 'pending_approval', template: 'knowledge' });

function catalogueRoutes(items = [ACTIVE, DRAFT, PENDING], next: string | null = null) {
  return [['GET', '/v1/agents', reply({ items, next_cursor: next })]] as Routes;
}

describe('AgentCataloguePage', () => {
  it('lists agents with their status, version, framework and template blurb', async () => {
    mockFetch(catalogueRoutes());
    renderWithProviders(<AgentCataloguePage />, { user: ADMIN_USER });
    expect(await screen.findByRole('heading', { name: 'Research Assistant' })).toBeTruthy();
    expect(screen.getByRole('heading', { name: 'Draft Bot' })).toBeTruthy();
    expect(screen.getByText('No description')).toBeTruthy();
    expect(screen.getAllByText('v3')).toHaveLength(3);
    expect(screen.getByText('Plans, searches the knowledge base and cites sources.')).toBeTruthy();
    expect(screen.getByText('active')).toBeTruthy();
    expect(screen.getByText('pending approval')).toBeTruthy();
  });

  it('offers workflow actions that match each agent status and the user permissions', async () => {
    mockFetch(catalogueRoutes());
    renderWithProviders(<AgentCataloguePage />, { user: ADMIN_USER });
    await screen.findByRole('heading', { name: 'Draft Bot' });
    expect(screen.getByRole('button', { name: 'Submit for review' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Publish' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Reject' })).toBeTruthy();
    expect(screen.getAllByRole('link', { name: 'Open editor' })).toHaveLength(3);
  });

  it('hides write actions from a user who can only read agents', async () => {
    mockFetch(catalogueRoutes());
    renderWithProviders(<AgentCataloguePage />, { user: BUSINESS_USER });
    await screen.findByRole('heading', { name: 'Draft Bot' });
    expect(screen.queryByRole('button', { name: 'Submit for review' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Publish' })).toBeNull();
    expect(screen.queryByRole('button', { name: /New agent/ })).toBeNull();
  });

  it('submits a draft for review and refreshes the list', async () => {
    const http = mockFetch([
      ...catalogueRoutes(),
      ['POST', '/v1/agents/agent-2/submit', reply({ ...DRAFT, status: 'pending_approval' })],
    ]);
    renderWithProviders(<AgentCataloguePage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'Submit for review' }));
    expect(await screen.findByText('Agent Draft Bot: submit')).toBeTruthy();
    await waitFor(() => expect(http.to('GET', '/v1/agents')).toHaveLength(2));
  });

  it('publishes a pending agent with an optional audit reason', async () => {
    const http = mockFetch([
      ...catalogueRoutes(),
      ['POST', '/v1/agents/agent-3/approve', reply({ ...PENDING, status: 'active' })],
    ]);
    renderWithProviders(<AgentCataloguePage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'Publish' }));

    const dialog = screen.getByRole('dialog', { name: 'Publish Pending Bot?' });
    fireEvent.change(within(dialog).getByLabelText(/Reason/), { target: { value: '  reviewed by security  ' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Confirm publish' }));

    expect(await screen.findByText('Agent Pending Bot: approve')).toBeTruthy();
    expect(http.to('POST', '/v1/agents/agent-3/approve')[0].body).toEqual({ decision: 'publish', reason: 'reviewed by security' });
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  });

  it('rejects a pending agent without a reason when the box is left blank', async () => {
    const http = mockFetch([
      ...catalogueRoutes(),
      ['POST', '/v1/agents/agent-3/approve', reply({ ...PENDING, status: 'draft' })],
    ]);
    renderWithProviders(<AgentCataloguePage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'Reject' }));
    fireEvent.click(screen.getByRole('button', { name: 'Confirm reject' }));
    await screen.findByText('Agent Pending Bot: approve');
    expect(http.to('POST', '/v1/agents/agent-3/approve')[0].body).toEqual({ decision: 'reject' });
  });

  it('cancels the decision dialog without calling the API', async () => {
    const http = mockFetch(catalogueRoutes());
    renderWithProviders(<AgentCataloguePage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'Publish' }));
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(http.calls.filter((c) => c.method === 'POST')).toHaveLength(0);
  });

  it('shows a toast with the server message when a decision fails', async () => {
    mockFetch([
      ...catalogueRoutes(),
      ['POST', '/v1/agents/agent-2/submit', reply({ code: 'conflict', message: 'Already submitted', trace_id: 't' }, 409)],
    ]);
    renderWithProviders(<AgentCataloguePage />, { user: ADMIN_USER });
    fireEvent.click(await screen.findByRole('button', { name: 'Submit for review' }));
    expect(await screen.findByText('Already submitted')).toBeTruthy();
  });

  it('creates a new draft agent from the modal', async () => {
    const http = mockFetch([
      ...catalogueRoutes(),
      ['POST', '/v1/agents', reply(makeAgent({ id: 'agent-9', name: 'Newbie', status: 'draft', version: 1 }), 201)],
    ]);
    renderWithProviders(<AgentCataloguePage />, { user: ADMIN_USER });
    await screen.findByRole('heading', { name: 'Draft Bot' });

    fireEvent.click(screen.getByRole('button', { name: /New agent/ }));
    const dialog = screen.getByRole('dialog', { name: 'New agent' });
    const create = within(dialog).getByRole('button', { name: 'Create draft' });
    expect(create.hasAttribute('disabled')).toBe(true);

    fireEvent.change(within(dialog).getByLabelText('Name'), { target: { value: 'Newbie' } });
    fireEvent.change(within(dialog).getByLabelText('Description'), { target: { value: 'Fresh' } });
    fireEvent.change(within(dialog).getByLabelText('Framework'), { target: { value: 'strands' } });
    fireEvent.change(within(dialog).getByLabelText('Template'), { target: { value: 'workflow' } });
    fireEvent.click(create);

    expect(await screen.findByText('Agent created as draft')).toBeTruthy();
    const [call] = http.to('POST', '/v1/agents');
    expect(call.body).toMatchObject({
      name: 'Newbie',
      description: 'Fresh',
      framework: 'strands',
      template: 'workflow',
      configuration: { system_prompt: '', tools: [], max_steps: 8, token_budget: 20000 },
    });
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  });

  it('keeps the create dialog open and reports the error when creation fails', async () => {
    mockFetch([
      ...catalogueRoutes(),
      ['POST', '/v1/agents', reply({ code: 'validation', message: 'Name already taken', trace_id: 't' }, 422)],
    ]);
    renderWithProviders(<AgentCataloguePage />, { user: ADMIN_USER });
    await screen.findByRole('heading', { name: 'Draft Bot' });
    fireEvent.click(screen.getByRole('button', { name: /New agent/ }));
    const dialog = screen.getByRole('dialog', { name: 'New agent' });
    fireEvent.change(within(dialog).getByLabelText('Name'), { target: { value: 'Dup' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Create draft' }));
    expect(await screen.findByText('Name already taken')).toBeTruthy();
    expect(screen.getByRole('dialog', { name: 'New agent' })).toBeTruthy();
  });

  it('loads the next page of agents', async () => {
    const http = mockFetch([
      ['GET', '/v1/agents', (call) => (call.query.get('cursor') ? reply({ items: [DRAFT], next_cursor: null }) : reply({ items: [ACTIVE], next_cursor: 'c2' }))],
    ]);
    renderWithProviders(<AgentCataloguePage />, { user: ADMIN_USER });
    await screen.findByRole('heading', { name: 'Research Assistant' });
    fireEvent.click(screen.getByRole('button', { name: 'Load more' }));
    expect(await screen.findByRole('heading', { name: 'Draft Bot' })).toBeTruthy();
    expect(http.to('GET', '/v1/agents')[1].query.get('cursor')).toBe('c2');
  });

  it('shows the empty state when no agents exist', async () => {
    mockFetch(catalogueRoutes([]));
    renderWithProviders(<AgentCataloguePage />, { user: ADMIN_USER });
    expect(await screen.findByText('No agents yet')).toBeTruthy();
  });

  it('shows the not-permitted state when the agents list is forbidden', async () => {
    mockFetch([['GET', '/v1/agents', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)]]);
    renderWithProviders(<AgentCataloguePage />, { user: ADMIN_USER });
    expect(await screen.findByText('Not permitted')).toBeTruthy();
  });

  it('shows an error banner with retry when the list fails', async () => {
    const http = mockFetch([['GET', '/v1/agents', reply({ code: 'internal', message: 'Database offline', trace_id: 'tr-1' }, 500)]]);
    renderWithProviders(<AgentCataloguePage />, { user: ADMIN_USER });
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain('Database offline');
    fireEvent.click(within(alert).getByRole('button', { name: 'Retry' }));
    await waitFor(() => expect(http.to('GET', '/v1/agents')).toHaveLength(2));
  });
});

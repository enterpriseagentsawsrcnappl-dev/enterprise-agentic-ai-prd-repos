import { screen, waitFor } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import App from './App';
import { mockFetch, reply, type Routes } from './test/fetchMock';
import { ADMIN_USER, BUILD_META, BUSINESS_USER, makeCollection } from './test/fixtures';
import { renderWithProviders } from './test/render';

/**
 * Routes that every page needs to render without error. Each one returns an empty,
 * valid payload so the page shows its own empty state.
 */
function baseRoutes(): Routes {
  return [
    ['GET', '/v1/meta/build', reply(BUILD_META)],
    ['GET', '/v1/agents', reply({ items: [], next_cursor: null })],
    ['GET', '/v1/runs', reply({ items: [], next_cursor: null })],
    ['GET', '/v1/observability/summary', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)],
    ['GET', '/v1/approvals', reply({ items: [], next_cursor: null })],
    ['GET', '/v1/knowledge/collections', reply({ items: [makeCollection()], next_cursor: null })],
    ['GET', '/v1/knowledge/collections/col-1/documents', reply({ items: [], next_cursor: null })],
    ['GET', '/v1/tools', reply({ items: [], next_cursor: null })],
    ['GET', '/v1/tools/invocations', reply({ items: [], next_cursor: null })],
    ['GET', '/v1/policies', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)],
    ['GET', '/v1/policies/decisions', reply({ items: [], next_cursor: null })],
    ['GET', '/v1/memory/settings', reply({ enabled: true })],
    ['GET', '/v1/connectors', reply({ items: [], next_cursor: null })],
    ['GET', '/v1/tenants/current', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)],
    ['GET', '/v1/tenants/current/usage', reply({ code: 'forbidden', message: 'No', trace_id: 't' }, 403)],
    ['GET', '/v1/governance/audit', reply({ items: [], next_cursor: null })],
    ['GET', '/v1/evaluations/suites', reply([])],
    ['GET', '/v1/evaluations/runs', reply({ items: [], next_cursor: null })],
    ['GET', '/openapi.json', reply({ openapi: '3.1.0', info: { title: 'API', version: '1' }, paths: {} })],
  ];
}

describe('App routing', () => {
  it('sends an anonymous visitor from a protected page to the login page', async () => {
    mockFetch(baseRoutes());
    const { location } = renderWithProviders(<App />, { route: '/agents' });
    await waitFor(() => expect(location()).toBe('/login'));
    expect(screen.getByRole('heading', { name: 'Sign in' })).toBeTruthy();
  });

  it('renders the dashboard inside the app shell for a signed-in user', async () => {
    mockFetch(baseRoutes());
    renderWithProviders(<App />, { route: '/', user: ADMIN_USER });
    expect(await screen.findByRole('heading', { name: 'Welcome, Alice Admin' })).toBeTruthy();
    expect(screen.getByRole('navigation', { name: 'Main navigation' })).toBeTruthy();
  });

  it('serves the public login page without a session', () => {
    mockFetch(baseRoutes());
    renderWithProviders(<App />, { route: '/login' });
    expect(screen.getByRole('heading', { name: 'Sign in' })).toBeTruthy();
  });

  it('blocks a page whose permission the user lacks and shows the not-permitted state', async () => {
    mockFetch(baseRoutes());
    renderWithProviders(<App />, { route: '/admin/tenant', user: BUSINESS_USER });
    expect(await screen.findByText('Not permitted')).toBeTruthy();
    expect(screen.getByText(/"tenants:manage" permission/)).toBeTruthy();
  });

  it('opens a permitted admin page for a user who holds the permission', async () => {
    mockFetch(baseRoutes());
    renderWithProviders(<App />, { route: '/admin/policies', user: ADMIN_USER });
    expect(await screen.findByRole('heading', { name: 'Policies' })).toBeTruthy();
  });

  it('opens the agent catalogue route with the agent id param', async () => {
    mockFetch([...baseRoutes(), ['GET', '/v1/agents/agent-1', reply({ code: 'not_found', message: 'gone', trace_id: 't' }, 404)], ['GET', '/v1/agents/agent-1/tools', reply([])]]);
    renderWithProviders(<App />, { route: '/agents/agent-1', user: ADMIN_USER });
    expect((await screen.findByRole('alert')).textContent).toContain('gone');
  });

  it('shows the not-found page for an unknown path', async () => {
    mockFetch(baseRoutes());
    renderWithProviders(<App />, { route: '/no/such/page', user: ADMIN_USER });
    expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeTruthy();
  });

  it('renders the static knowledge and learn routes', async () => {
    mockFetch(baseRoutes());
    renderWithProviders(<App />, { route: '/learn', user: ADMIN_USER });
    expect(await screen.findByRole('heading', { name: 'Learn' })).toBeTruthy();
  });

  it('opens a public knowledge page inside the shell', async () => {
    mockFetch(baseRoutes());
    renderWithProviders(<App />, { route: '/knowledge/glossary', user: ADMIN_USER });
    expect(await screen.findByRole('heading', { name: 'Term Glossary' })).toBeTruthy();
  });
});

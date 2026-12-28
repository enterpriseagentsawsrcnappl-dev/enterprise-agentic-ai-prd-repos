import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { ApiReferencePage } from './ApiReferencePage';
import { mockFetch, reply } from '../../test/fetchMock';
import { ADMIN_USER, OPENAPI_DOC } from '../../test/fixtures';
import { renderWithProviders } from '../../test/render';
import { setToken } from '../../api/client';

describe('ApiReferencePage', () => {
  it('loads the public OpenAPI document without a token and summarises it', async () => {
    const http = mockFetch([['GET', '/openapi.json', reply(OPENAPI_DOC)]]);
    renderWithProviders(<ApiReferencePage />, { user: ADMIN_USER });
    expect(await screen.findByRole('heading', { name: 'Agent Studio API' })).toBeTruthy();
    expect(screen.getByText('version 1.4.0 · OpenAPI 3.1.0 · 3 operations')).toBeTruthy();
    expect(http.to('GET', '/openapi.json')[0].headers.authorization).toBeUndefined();
  });

  it('groups operations by tag with counts', async () => {
    mockFetch([['GET', '/openapi.json', reply(OPENAPI_DOC)]]);
    renderWithProviders(<ApiReferencePage />);
    expect(await screen.findByRole('region', { name: 'runs operations' })).toBeTruthy();
    expect(screen.getByRole('heading', { name: /agents/ }).textContent).toContain('(2)');
    expect(screen.getByRole('heading', { name: /runs/ }).textContent).toContain('(1)');
    expect(screen.getByRole('link', { name: /Open Swagger UI/ }).getAttribute('href')).toBe('/docs');
    expect(screen.getByRole('link', { name: /Raw openapi.json/ }).getAttribute('href')).toBe('/openapi.json');
  });

  it('filters operations by path, method or summary and shows an empty state', async () => {
    mockFetch([['GET', '/openapi.json', reply(OPENAPI_DOC)]]);
    renderWithProviders(<ApiReferencePage />);
    await screen.findByRole('region', { name: 'runs operations' });
    fireEvent.change(screen.getByLabelText('Filter operations'), { target: { value: 'post' } });
    expect(screen.queryByRole('region', { name: 'runs operations' })).toBeNull();
    expect(screen.getByRole('region', { name: 'agents operations' })).toBeTruthy();
    fireEvent.change(screen.getByLabelText('Filter operations'), { target: { value: 'no-such-route' } });
    expect(screen.getByText('No operations match')).toBeTruthy();
  });

  it('expands an operation to show its parameters, body schema and response codes', async () => {
    mockFetch([['GET', '/openapi.json', reply(OPENAPI_DOC)]]);
    renderWithProviders(<ApiReferencePage />);
    const toggle = await screen.findByRole('button', { name: /\/v1\/agents\/\{agent_id\}/ });
    fireEvent.click(toggle);
    expect(toggle.getAttribute('aria-expanded')).toBe('true');
    const table = screen.getByRole('table');
    expect(within(table).getByText('agent_id')).toBeTruthy();
    expect(within(table).getByText('Agent id')).toBeTruthy();
    expect(screen.getByText('404')).toBeTruthy();
    // A path with a placeholder cannot be tried with a single GET.
    expect(screen.queryByRole('button', { name: /Try it/ })).toBeNull();
    fireEvent.click(toggle);
    expect(toggle.getAttribute('aria-expanded')).toBe('false');
  });

  it('names the request body schema for a POST operation', async () => {
    mockFetch([['GET', '/openapi.json', reply(OPENAPI_DOC)]]);
    renderWithProviders(<ApiReferencePage />);
    fireEvent.click(await screen.findByRole('button', { name: /POST\s*\/v1\/agents/ }));
    expect(screen.getByText('AgentCreate')).toBeTruthy();
  });

  it('tries a simple GET with the bearer token and shows status and trace id', async () => {
    setToken('tok-api');
    const http = mockFetch([
      ['GET', '/openapi.json', reply(OPENAPI_DOC)],
      ['GET', '/v1/runs', reply({ items: [], next_cursor: null }, 200, { 'X-Trace-Id': 'tr-api-1' })],
    ]);
    renderWithProviders(<ApiReferencePage />);
    fireEvent.click(await screen.findByRole('button', { name: /\/v1\/runs/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Try it (GET with your token)' }));
    expect(await screen.findByText(/HTTP 200 · trace tr-api-1/)).toBeTruthy();
    expect(http.to('GET', '/v1/runs')[0].headers.authorization).toBe('Bearer tok-api');
  });

  it('reports a network failure from the try-it request', async () => {
    mockFetch([
      ['GET', '/openapi.json', reply(OPENAPI_DOC)],
      ['GET', '/v1/runs', () => Promise.reject(new TypeError('network down'))],
    ]);
    renderWithProviders(<ApiReferencePage />);
    fireEvent.click(await screen.findByRole('button', { name: /\/v1\/runs/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Try it (GET with your token)' }));
    expect(await screen.findByText('network down')).toBeTruthy();
    await waitFor(() => expect(screen.getByRole('button', { name: 'Try it (GET with your token)' }).hasAttribute('disabled')).toBe(false));
  });

  it('shows the error with retry when the document cannot be loaded', async () => {
    const http = mockFetch([['GET', '/openapi.json', reply({ code: 'internal', message: 'Schema build failed', trace_id: 'tr-oa' }, 500)]]);
    renderWithProviders(<ApiReferencePage />);
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain('Schema build failed');
    fireEvent.click(within(alert).getByRole('button', { name: 'Retry' }));
    await waitFor(() => expect(http.to('GET', '/openapi.json')).toHaveLength(2));
  });
});

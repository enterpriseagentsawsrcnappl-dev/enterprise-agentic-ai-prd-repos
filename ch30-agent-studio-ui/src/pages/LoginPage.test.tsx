import { fireEvent, screen, waitFor } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { DEMO_ACCOUNTS, DEMO_PASSWORD, LoginPage } from './LoginPage';
import { mockFetch, reply } from '../test/fetchMock';
import { BUSINESS_USER } from '../test/fixtures';
import { renderWithProviders } from '../test/render';
import { TOKEN_KEY } from '../api/client';

function fill(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

describe('LoginPage', () => {
  it('lists the demo accounts behind a disclosure with the shared demo password', () => {
    renderWithProviders(<LoginPage />, { route: '/login', path: '/login' });
    expect(screen.getByText('Demo accounts')).toBeTruthy();
    expect(screen.getAllByRole('row')).toHaveLength(DEMO_ACCOUNTS.length + 1);
    expect(screen.getByText(DEMO_PASSWORD)).toBeTruthy();
  });

  it('keeps the submit button disabled until both fields have a value', () => {
    renderWithProviders(<LoginPage />, { route: '/login', path: '/login' });
    const submit = screen.getByRole('button', { name: 'Sign in' });
    expect(submit.hasAttribute('disabled')).toBe(true);
    fill('Username', 'alice');
    expect(submit.hasAttribute('disabled')).toBe(true);
    fill('Password', 'x');
    expect(submit.hasAttribute('disabled')).toBe(false);
  });

  it('fills both fields from a demo account row', () => {
    renderWithProviders(<LoginPage />, { route: '/login', path: '/login' });
    fireEvent.click(screen.getAllByRole('button', { name: 'Fill' })[1]);
    expect((screen.getByLabelText('Username') as HTMLInputElement).value).toBe('dev');
    expect((screen.getByLabelText('Password') as HTMLInputElement).value).toBe(DEMO_PASSWORD);
  });

  it('signs in with trimmed credentials, stores the session and goes to the dashboard', async () => {
    const http = mockFetch([
      ['POST', '/v1/auth/login', reply({ access_token: 'tok-biz', token_type: 'bearer', expires_in: 900, user: BUSINESS_USER })],
    ]);
    const { location } = renderWithProviders(<LoginPage />, { route: '/login', path: '/login' });
    fill('Username', '  biz  ');
    fill('Password', DEMO_PASSWORD);
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));

    await waitFor(() => expect(location()).toBe('/'));
    expect(http.to('POST', '/v1/auth/login')[0].body).toEqual({ username: 'biz', password: DEMO_PASSWORD });
    expect(sessionStorage.getItem(TOKEN_KEY)).toBe('tok-biz');
  });

  it('shows the server error and stays on the login form when credentials are wrong', async () => {
    mockFetch([
      ['POST', '/v1/auth/login', reply({ code: 'invalid_credentials', message: 'Wrong username or password', trace_id: 'tr-login' }, 401)],
    ]);
    const { location } = renderWithProviders(<LoginPage />, { route: '/login', path: '/login' });
    fill('Username', 'alice');
    fill('Password', 'bad');
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));

    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain('Wrong username or password');
    expect(alert.textContent).toContain('tr-login');
    expect(location()).toBe('/login');
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeTruthy();
  });

  it('shows a busy label while the request is in flight', async () => {
    let release!: () => void;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    mockFetch([
      [
        'POST',
        '/v1/auth/login',
        async () => {
          await gate;
          return reply({ access_token: 't', token_type: 'bearer', expires_in: 1, user: BUSINESS_USER });
        },
      ],
    ]);
    renderWithProviders(<LoginPage />, { route: '/login', path: '/login' });
    fill('Username', 'alice');
    fill('Password', 'pw');
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByRole('button', { name: 'Signing in...' })).toBeTruthy();
    release();
    await waitFor(() => expect(sessionStorage.getItem(TOKEN_KEY)).toBe('t'));
  });

  it('redirects a visitor who is already signed in', () => {
    const { location } = renderWithProviders(<LoginPage />, { route: '/login', path: '/login', user: BUSINESS_USER });
    expect(location()).toBe('/');
  });
});

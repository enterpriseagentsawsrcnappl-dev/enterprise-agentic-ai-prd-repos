import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { useState } from 'react';
import { AuthProvider, useAuth } from './AuthContext';
import { TOKEN_KEY, UNAUTHORIZED_EVENT, USER_KEY } from '../api/client';
import { mockFetch, reply } from '../test/fetchMock';
import { ADMIN_USER, BUSINESS_USER } from '../test/fixtures';
import { seedSession } from '../test/render';

function Probe() {
  const { user, token, login, logout, can } = useAuth();
  const [result, setResult] = useState('');
  return (
    <div>
      <p data-testid="user">{user ? user.username : 'anonymous'}</p>
      <p data-testid="token">{token ?? 'no-token'}</p>
      <p data-testid="can-write">{can('agents:write') ? 'yes' : 'no'}</p>
      <button onClick={() => login('alice', 'Demo#2026').then((u) => setResult(`ok:${u.username}`)).catch(() => setResult('failed'))}>
        sign in
      </button>
      <button onClick={logout}>sign out</button>
      <p data-testid="result">{result}</p>
    </div>
  );
}

function renderAuth() {
  return render(
    <AuthProvider>
      <Probe />
    </AuthProvider>,
  );
}

describe('AuthProvider', () => {
  it('starts anonymous when nothing is stored', () => {
    renderAuth();
    expect(screen.getByTestId('user').textContent).toBe('anonymous');
    expect(screen.getByTestId('token').textContent).toBe('no-token');
  });

  it('restores the user and token from session storage on mount', () => {
    seedSession(ADMIN_USER, 'stored-token');
    renderAuth();
    expect(screen.getByTestId('user').textContent).toBe('alice');
    expect(screen.getByTestId('token').textContent).toBe('stored-token');
    expect(screen.getByTestId('can-write').textContent).toBe('yes');
  });

  it('ignores a corrupt stored user and stays anonymous', () => {
    sessionStorage.setItem(TOKEN_KEY, 'stored-token');
    sessionStorage.setItem(USER_KEY, '{not json');
    renderAuth();
    expect(screen.getByTestId('user').textContent).toBe('anonymous');
  });

  it('logs in, stores the token and user, and exposes permissions', async () => {
    const http = mockFetch([
      ['POST', '/v1/auth/login', reply({ access_token: 'new-token', token_type: 'bearer', expires_in: 3600, user: BUSINESS_USER })],
    ]);
    renderAuth();
    fireEvent.click(screen.getByRole('button', { name: 'sign in' }));

    await waitFor(() => expect(screen.getByTestId('result').textContent).toBe('ok:biz'));
    expect(screen.getByTestId('user').textContent).toBe('biz');
    expect(screen.getByTestId('token').textContent).toBe('new-token');
    expect(screen.getByTestId('can-write').textContent).toBe('no');
    expect(sessionStorage.getItem(TOKEN_KEY)).toBe('new-token');
    expect(JSON.parse(sessionStorage.getItem(USER_KEY) ?? '{}').username).toBe('biz');

    const [call] = http.to('POST', '/v1/auth/login');
    expect(call.body).toEqual({ username: 'alice', password: 'Demo#2026' });
    expect(call.headers.Authorization).toBeUndefined();
  });

  it('reports a failed login and keeps the session anonymous', async () => {
    mockFetch([['POST', '/v1/auth/login', reply({ code: 'invalid_credentials', message: 'Bad password', trace_id: 't' }, 401)]]);
    renderAuth();
    fireEvent.click(screen.getByRole('button', { name: 'sign in' }));
    await waitFor(() => expect(screen.getByTestId('result').textContent).toBe('failed'));
    expect(screen.getByTestId('user').textContent).toBe('anonymous');
    expect(sessionStorage.getItem(TOKEN_KEY)).toBeNull();
  });

  it('clears the session on logout', () => {
    seedSession(ADMIN_USER, 'stored-token');
    renderAuth();
    fireEvent.click(screen.getByRole('button', { name: 'sign out' }));
    expect(screen.getByTestId('user').textContent).toBe('anonymous');
    expect(screen.getByTestId('token').textContent).toBe('no-token');
    expect(sessionStorage.getItem(TOKEN_KEY)).toBeNull();
    expect(sessionStorage.getItem(USER_KEY)).toBeNull();
  });

  it('signs out when an unauthorized event is raised by any request', async () => {
    seedSession(ADMIN_USER, 'stored-token');
    renderAuth();
    expect(screen.getByTestId('user').textContent).toBe('alice');
    act(() => {
      window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT));
    });
    expect(screen.getByTestId('user').textContent).toBe('anonymous');
    expect(sessionStorage.getItem(TOKEN_KEY)).toBeNull();
  });

  it('throws when useAuth is used outside the provider', () => {
    function Lonely() {
      useAuth();
      return null;
    }
    const spy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    expect(() => render(<Lonely />)).toThrow('useAuth must be used inside AuthProvider');
    spy.mockRestore();
  });
});

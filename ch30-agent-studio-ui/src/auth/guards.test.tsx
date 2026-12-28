import { describe, expect, it } from 'vitest';
import { screen } from '@testing-library/react';
import { Route, Routes } from 'react-router-dom';
import { RequireAuth, RequirePerm } from './guards';
import { renderWithProviders } from '../test/render';
import { ADMIN_USER, BUSINESS_USER } from '../test/fixtures';

function Protected() {
  return <p>secret area</p>;
}

describe('RequireAuth', () => {
  it('sends anonymous visitors to /login and remembers where they were going', () => {
    const { location } = renderWithProviders(
      <Routes>
        <Route path="/login" element={<p>login screen</p>} />
        <Route
          path="/runs"
          element={
            <RequireAuth>
              <Protected />
            </RequireAuth>
          }
        />
      </Routes>,
      { route: '/runs' },
    );
    expect(screen.getByText('login screen')).toBeTruthy();
    expect(screen.queryByText('secret area')).toBeNull();
    expect(location()).toBe('/login');
  });

  it('renders children for a signed-in user', () => {
    renderWithProviders(
      <RequireAuth>
        <Protected />
      </RequireAuth>,
      { user: BUSINESS_USER },
    );
    expect(screen.getByText('secret area')).toBeTruthy();
  });
});

describe('RequirePerm', () => {
  it('renders children when the user holds the permission', () => {
    renderWithProviders(
      <RequirePerm permission="runs:read">
        <Protected />
      </RequirePerm>,
      { user: BUSINESS_USER },
    );
    expect(screen.getByText('secret area')).toBeTruthy();
  });

  it('shows the not-permitted state and names the missing permission', () => {
    renderWithProviders(
      <RequirePerm permission="tenants:manage">
        <Protected />
      </RequirePerm>,
      { user: BUSINESS_USER },
    );
    expect(screen.queryByText('secret area')).toBeNull();
    expect(screen.getByText('Not permitted')).toBeTruthy();
    expect(screen.getByText(/"tenants:manage" permission/)).toBeTruthy();
  });

  it('lets an admin through every gate', () => {
    renderWithProviders(
      <RequirePerm permission="tenants:manage">
        <Protected />
      </RequirePerm>,
      { user: ADMIN_USER },
    );
    expect(screen.getByText('secret area')).toBeTruthy();
  });
});

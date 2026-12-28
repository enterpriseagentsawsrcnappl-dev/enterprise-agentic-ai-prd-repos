import type { ReactElement } from 'react';
import { render } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { TOKEN_KEY, USER_KEY } from '../api/client';
import type { User } from '../api/types';
import { AuthProvider } from '../auth/AuthContext';
import { ToastProvider } from '../components/ui';

/** Puts a signed-in session into sessionStorage, the same place login writes it. */
export function seedSession(user: User, token = 'test-token'): void {
  sessionStorage.setItem(TOKEN_KEY, token);
  sessionStorage.setItem(USER_KEY, JSON.stringify(user));
}

function LocationProbe() {
  const location = useLocation();
  return <output data-testid="location">{location.pathname}</output>;
}

export interface RenderOptions {
  /** Initial URL. */
  route?: string;
  /** Route pattern the element is mounted on. Defaults to every path. */
  path?: string;
  /** When set, the session is seeded before render. */
  user?: User | null;
}

/** Renders a page inside the same providers the app uses, with a router at `route`. */
export function renderWithProviders(ui: ReactElement, opts: RenderOptions = {}) {
  if (opts.user) seedSession(opts.user);
  const result = render(
    <MemoryRouter initialEntries={[opts.route ?? '/']}>
      <AuthProvider>
        <ToastProvider>
          <Routes>
            <Route path={opts.path ?? '*'} element={ui} />
          </Routes>
          <LocationProbe />
        </ToastProvider>
      </AuthProvider>
    </MemoryRouter>,
  );
  return {
    ...result,
    /** Current router pathname, read from the probe. */
    location: () => result.getByTestId('location').textContent,
  };
}

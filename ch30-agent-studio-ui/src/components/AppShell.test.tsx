import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { AppShell, NAV_GROUPS, visibleNav } from './AppShell';
import { mockFetch, reply } from '../test/fetchMock';
import { ADMIN_USER, BUILD_META, BUSINESS_USER, READER_USER } from '../test/fixtures';
import { renderWithProviders } from '../test/render';
import { TOKEN_KEY } from '../api/client';

describe('visibleNav', () => {
  it('shows every item to a user with all permissions', () => {
    const total = NAV_GROUPS.reduce((n, g) => n + g.items.length, 0);
    const visible = visibleNav(ADMIN_USER).reduce((n, g) => n + g.items.length, 0);
    expect(visible).toBe(total);
  });

  it('hides items whose permission the user lacks and drops empty groups', () => {
    const groups = visibleNav(READER_USER);
    const labels = groups.flatMap((g) => g.items.map((i) => i.label));
    expect(labels).toContain('Run Timeline');
    expect(labels).not.toContain('Playground');
    expect(labels).not.toContain('MCP Tools');
    expect(groups.map((g) => g.id)).not.toContain('admin');
  });

  it('returns only the ungated items for an anonymous user', () => {
    const labels = visibleNav(null).flatMap((g) => g.items.map((i) => i.label));
    expect(labels).toEqual(
      expect.arrayContaining(['Approvals', 'Term Glossary', 'About this Project', 'API Reference']),
    );
    expect(labels).not.toContain('Agent Catalogue');
  });
});

describe('AppShell', () => {
  it('renders the navigation the user may see and the user identity', async () => {
    mockFetch([['GET', '/v1/meta/build', reply(BUILD_META)]]);
    renderWithProviders(<AppShell />, { user: BUSINESS_USER });

    const nav = screen.getByRole('navigation', { name: 'Main navigation' });
    expect(within(nav).getByRole('link', { name: /Agent Catalogue/ })).toBeTruthy();
    expect(within(nav).queryByRole('link', { name: /MCP Tools/ })).toBeNull();
    expect(screen.getByText('Bea Business')).toBeTruthy();
    expect(screen.getByText('business_user')).toBeTruthy();
    expect(screen.getByText('acme')).toBeTruthy();
    await waitFor(() => expect(screen.getByText(/v1\.4\.0 · sandbox/)).toBeTruthy());
  });

  it('shows a warning pill when build metadata cannot be loaded', async () => {
    mockFetch([['GET', '/v1/meta/build', reply({ code: 'down', message: 'x', trace_id: 't' }, 503)]]);
    renderWithProviders(<AppShell />, { user: ADMIN_USER });
    await waitFor(() => expect(screen.getByText('build info unavailable')).toBeTruthy());
  });

  it('signs the user out from the top bar', async () => {
    mockFetch([['GET', '/v1/meta/build', reply(BUILD_META)]]);
    renderWithProviders(<AppShell />, { user: ADMIN_USER });
    fireEvent.click(screen.getByRole('button', { name: /Sign out/ }));
    await waitFor(() => expect(sessionStorage.getItem(TOKEN_KEY)).toBeNull());
  });

  it('toggles the mobile navigation and reports its state', () => {
    mockFetch([['GET', '/v1/meta/build', reply(BUILD_META)]]);
    renderWithProviders(<AppShell />, { user: ADMIN_USER });
    const toggle = screen.getByRole('button', { name: 'Toggle navigation' });
    expect(toggle.getAttribute('aria-expanded')).toBe('false');
    fireEvent.click(toggle);
    expect(toggle.getAttribute('aria-expanded')).toBe('true');
  });

  it('closes the mobile navigation after a link is followed', async () => {
    mockFetch([['GET', '/v1/meta/build', reply(BUILD_META)]]);
    const { location } = renderWithProviders(<AppShell />, { user: ADMIN_USER });
    fireEvent.click(screen.getByRole('button', { name: 'Toggle navigation' }));
    fireEvent.click(screen.getByRole('link', { name: /Term Glossary/ }));
    expect(location()).toBe('/knowledge/glossary');
    expect(screen.getByRole('button', { name: 'Toggle navigation' }).getAttribute('aria-expanded')).toBe('false');
  });
});

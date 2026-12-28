import { useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { api } from '../api/client';
import type { BuildMeta } from '../api/types';
import { useAuth } from '../auth/AuthContext';
import { hasPermission } from '../lib/helpers';
import { useAsync } from '../hooks/useAsync';
import { Icon, type IconName } from './icons';
import { StatusPill } from './ui';

interface NavItem {
  to: string;
  label: string;
  icon: IconName;
  permission?: string;
  end?: boolean;
}

export interface NavGroup {
  id: string;
  label: string;
  items: NavItem[];
}

/** Left navigation. Order matters: it is the order users see on screen. */
export const NAV_GROUPS: NavGroup[] = [
  {
    id: 'workspace',
    label: 'Workspace',
    items: [
      { to: '/', label: 'Dashboard', icon: 'dashboard', end: true },
      { to: '/agents', label: 'Agent Catalogue', icon: 'agents', permission: 'agents:read' },
      { to: '/playground', label: 'Playground', icon: 'playground', permission: 'runs:create' },
      { to: '/runs', label: 'Run Timeline', icon: 'runs', permission: 'runs:read' },
      { to: '/approvals', label: 'Approvals', icon: 'approvals' },
    ],
  },
  {
    id: 'knowledge',
    label: 'Knowledge Base',
    items: [
      { to: '/knowledge', label: 'Documents & Search', icon: 'knowledge', permission: 'knowledge:read', end: true },
      { to: '/knowledge/glossary', label: 'Term Glossary', icon: 'glossary' },
      { to: '/knowledge/about', label: 'About this Project', icon: 'about' },
      { to: '/knowledge/tools', label: 'Tools & Frameworks', icon: 'tools' },
      { to: '/knowledge/code', label: 'Code Explainer', icon: 'code' },
    ],
  },
  {
    id: 'admin',
    label: 'Administration',
    items: [
      { to: '/admin/tools', label: 'MCP Tools', icon: 'tools', permission: 'tools:read' },
      { to: '/admin/policies', label: 'Policies', icon: 'shield', permission: 'policies:read' },
      { to: '/admin/memory', label: 'Memory', icon: 'user', permission: 'memory:read' },
      { to: '/admin/connectors', label: 'Connectors', icon: 'external', permission: 'connectors:manage' },
      { to: '/admin/tenant', label: 'Tenant & Quotas', icon: 'admin', permission: 'tenants:manage' },
      { to: '/admin/audit', label: 'Governance & Audit', icon: 'shield', permission: 'governance:read' },
      { to: '/admin/evaluations', label: 'Evaluations', icon: 'approvals', permission: 'evaluations:run' },
      { to: '/admin/observability', label: 'Observability', icon: 'runs', permission: 'observability:read' },
    ],
  },
  {
    id: 'developer',
    label: 'Developer',
    items: [{ to: '/api', label: 'API Reference', icon: 'api' }],
  },
];

/** Returns only the groups and items this user may see. Empty groups are dropped. */
export function visibleNav(user: { permissions: string[] } | null): NavGroup[] {
  return NAV_GROUPS.map((g) => ({
    ...g,
    items: g.items.filter((i) => !i.permission || hasPermission(user, i.permission)),
  })).filter((g) => g.items.length > 0);
}

export function AppShell() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const [navOpen, setNavOpen] = useState(false);
  const build = useAsync(() => api<BuildMeta>('/v1/meta/build', { auth: false }), []);
  const groups = visibleNav(user);

  return (
    <div className={`shell ${navOpen ? 'nav-open' : ''}`}>
      <aside className="sidebar" id="primary-nav" aria-label="Primary">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            <Icon name="agents" size={20} />
          </span>
          <div>
            <strong>Agent Studio</strong>
            <span className="brand-sub">Enterprise agentic AI</span>
          </div>
        </div>
        <nav aria-label="Main navigation" className="nav">
          {groups.map((group) => (
            <div className="nav-group" key={group.id}>
              <p className="nav-label" id={`nav-${group.id}`}>{group.label}</p>
              <ul aria-labelledby={`nav-${group.id}`}>
                {group.items.map((item) => (
                  <li key={item.to}>
                    <NavLink
                      to={item.to}
                      end={item.end}
                      className={({ isActive }) => `nav-link ${isActive ? 'nav-link-active' : ''}`}
                      onClick={() => setNavOpen(false)}
                    >
                      <Icon name={item.icon} />
                      <span>{item.label}</span>
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>
        <div className="nav-footer">
          <hr className="nav-divider" />
          <NavLink to="/learn" className={({ isActive }) => `nav-link ${isActive ? 'nav-link-active' : ''}`} onClick={() => setNavOpen(false)}>
            <Icon name="learn" />
            <span>Check My Understanding</span>
          </NavLink>
        </div>
      </aside>

      <div className="main-col">
        <header className="topbar">
          <button
            type="button"
            className="btn btn-ghost btn-icon nav-toggle"
            aria-expanded={navOpen}
            aria-controls="primary-nav"
            onClick={() => setNavOpen((v) => !v)}
            aria-label="Toggle navigation"
          >
            <Icon name="menu" />
          </button>
          <div className="topbar-meta">
            <span className="chip" title="Tenant">
              <span className="chip-label">Tenant</span> {user?.tenant_slug ?? '-'}
            </span>
            {build.data && (
              <span className="chip chip-muted" title="Build metadata">
                v{build.data.version} · {build.data.environment} · LLM {build.data.llm_provider} · embed {build.data.embedding_provider} · auth {build.data.auth_mode}
              </span>
            )}
            {build.error !== null && <StatusPill status="unavailable" label="build info unavailable" />}
          </div>
          <div className="topbar-user">
            <span className="avatar" aria-hidden="true">{(user?.display_name ?? '?').slice(0, 1).toUpperCase()}</span>
            <div className="who">
              <strong>{user?.display_name}</strong>
              <span className="role">{user?.roles.join(', ') || 'no role'}</span>
            </div>
            <button type="button" className="btn btn-ghost btn-sm" onClick={logout}>
              <Icon name="logout" size={16} /> Sign out
            </button>
          </div>
        </header>
        <main id="main" className="content" key={location.pathname.split('/')[1] ?? 'root'} tabIndex={-1}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}

import { useState, type FormEvent } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { ErrorBanner } from '../components/ui';
import { Icon } from '../components/icons';

// Demo credentials are for local and sandbox use only. Never reuse them in production.
export const DEMO_ACCOUNTS = [
  { username: 'alice', role: 'platform_admin', blurb: 'Everything, including tenant quotas' },
  { username: 'dev', role: 'agent_developer', blurb: 'Build agents, run playground, submit for review' },
  { username: 'sec', role: 'security_admin', blurb: 'Policies, governance, approvals' },
  { username: 'biz', role: 'business_user', blurb: 'Run agents and decide approvals' },
  { username: 'sre', role: 'sre', blurb: 'Observability, runs, evaluations' },
];
export const DEMO_PASSWORD = 'Demo#2026';

export function LoginPage() {
  const { login, user } = useAuth();
  const navigate = useNavigate();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  if (user) return <Navigate to="/" replace />;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(username.trim(), password);
      navigate('/', { replace: true });
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login-page">
      <div className="login-wrap">
        <section className="login-hero enter" aria-label="About Agent Studio">
          <span className="brand-mark" aria-hidden="true"><Icon name="agents" size={22} /></span>
          <h1 style={{ marginTop: 14 }}>Agent Studio</h1>
          <p className="subtitle">Build, govern and observe enterprise agents: policy-checked tools, approvals, grounded knowledge and full run traces.</p>
          <ul className="muted">
            <li>Every tool call passes schema checks, OPA policy and approval gates.</li>
            <li>Answers cite the documents they came from.</li>
            <li>Every response carries a trace id for support.</li>
          </ul>
        </section>

        <section className="card enter" style={{ animationDelay: '120ms' }} aria-labelledby="login-title">
          <h2 id="login-title">Sign in</h2>
          <ErrorBanner error={error} />
          <form onSubmit={submit} noValidate>
            <div className="field">
              <label htmlFor="username">Username</label>
              <input id="username" name="username" autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} required />
            </div>
            <div className="field">
              <label htmlFor="password">Password</label>
              <input id="password" name="password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
            </div>
            <button type="submit" className="btn btn-primary" disabled={busy || !username || !password} style={{ width: '100%' }}>
              {busy ? 'Signing in...' : 'Sign in'}
            </button>
          </form>

          <details className="demo-accounts" style={{ marginTop: 18 }}>
            <summary>Demo accounts</summary>
            <p className="small muted">
              Password for every demo user: <code>{DEMO_PASSWORD}</code> (demo only).
            </p>
            <table>
              <thead>
                <tr>
                  <th scope="col">User</th>
                  <th scope="col">Role</th>
                  <th scope="col"><span className="sr-only">Action</span></th>
                </tr>
              </thead>
              <tbody>
                {DEMO_ACCOUNTS.map((a) => (
                  <tr key={a.username}>
                    <td><code>{a.username}</code></td>
                    <td>
                      {a.role}
                      <div className="small muted">{a.blurb}</div>
                    </td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        onClick={() => {
                          setUsername(a.username);
                          setPassword(DEMO_PASSWORD);
                        }}
                      >
                        Fill
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
          <p className="small muted" style={{ marginTop: 14 }}>
            <Icon name="shield" size={14} /> Tokens are kept in session storage only and cleared when the tab closes.
          </p>
        </section>
      </div>
    </div>
  );
}

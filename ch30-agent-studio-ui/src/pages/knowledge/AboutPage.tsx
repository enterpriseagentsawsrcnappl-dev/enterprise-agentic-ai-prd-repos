import { ArchitectureFlow } from '../../components/ArchitectureFlow';
import { Card, PageHeader, StatusPill } from '../../components/ui';
import { ARCHITECTURE_LAYERS, DELIVERY_PHASES, CAPABILITY_MAP, REFERENCE_APPS } from '../../content/about';

export function AboutPage() {
  const implemented = CAPABILITY_MAP.filter((p) => p.status === 'Implemented').length;
  return (
    <>
      <PageHeader
        eyebrow="Knowledge Base"
        title="About this Project"
        subtitle="An enterprise agentic AI platform built from 18 capability areas, each mapped to the module that implements it. It shows how agents, tools, knowledge, policy and operations fit together."
      />

      <div className="grid grid-3" style={{ marginBottom: 16 }}>
        <Card delay={0}><div className="kpi-label">Capability areas mapped</div><div className="kpi-value">{CAPABILITY_MAP.length}</div></Card>
        <Card delay={60}><div className="kpi-label">Marked implemented</div><div className="kpi-value">{implemented}</div></Card>
        <Card delay={120}><div className="kpi-label">Reference apps</div><div className="kpi-value">{REFERENCE_APPS.length}</div></Card>
      </div>

      <Card title="What the project is" delay={140}>
        <p>
          Agent Studio is the control plane for enterprise agents. A user chooses an agent, sends a message and watches each step:
          memory recall, knowledge retrieval, model calls, policy decisions, tool calls and approvals. Every tool call is checked against
          a schema and an Open Policy Agent (OPA) policy before it runs. Answers cite their sources, and every API response carries a trace id.
        </p>
        <p className="muted small">
          Stack: Python 3.12 with FastAPI, LangChain and LangGraph, PostgreSQL 16 with pgvector, Redis, OPA, React with Vite, and Docker Compose locally with Azure for deployment.
        </p>
      </Card>

      <Card title="Architecture" delay={200}>
        <ArchitectureFlow />
        <ul className="list" style={{ marginTop: 14 }}>
          {ARCHITECTURE_LAYERS.map((l) => (
            <li key={l.name}><strong>{l.name}:</strong> <span className="muted">{l.detail}</span></li>
          ))}
        </ul>
      </Card>

      <Card title="Reference applications" delay={260}>
        <div className="grid grid-3">
          {REFERENCE_APPS.map((app, i) => (
            <article key={app.name} className="card enter ref-card" style={{ animationDelay: `${i * 90}ms`, margin: 0 }}>
              <h3>{app.name}</h3>
              <span className="meta"><span>template: {app.template}</span></span>
              <p className="muted small" style={{ marginTop: 8 }}>{app.purpose}</p>
              <ol className="small">
                {app.flow.map((step) => <li key={step}>{step}</li>)}
              </ol>
            </article>
          ))}
        </div>
      </Card>

      <Card title="Capability coverage" delay={320}>
        <div className="table-wrap">
          <table className="coverage-table">
            <thead>
              <tr>
                <th scope="col">Area</th>
                <th scope="col">Title</th>
                <th scope="col">Implementing module</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {CAPABILITY_MAP.map((p) => (
                <tr key={p.id}>
                  <td>{p.id}</td>
                  <td>{p.title}</td>
                  <td><code>{p.module}</code></td>
                  <td>
                    <StatusPill
                      status={p.status === 'Implemented' ? 'enabled' : p.status === 'In progress' ? 'pending' : 'configured'}
                      label={p.status}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card title="Phased delivery plan" delay={380}>
        {DELIVERY_PHASES.map((p) => (
          <div className="phase" key={p.phase}>
            <div className="phase-badge">{p.phase}</div>
            <div>
              <strong>{p.title}</strong>
              <ul className="small muted">
                {p.scope.map((s) => <li key={s}>{s}</li>)}
              </ul>
            </div>
          </div>
        ))}
      </Card>
    </>
  );
}

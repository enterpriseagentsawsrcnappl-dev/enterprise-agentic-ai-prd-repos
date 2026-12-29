# ch30-agent-studio-ui

**Book chapter 30: Enterprise Agent Platform APIs, Developer Experience and Self-Service.** Agent Studio: React 18, TypeScript and Vite control-plane UI. It talks to the platform API only.

## Architecture and flow diagrams

### Architecture

```mermaid
flowchart LR
  Browser["Browser"] --> Main["main.tsx and App.tsx routes"]
  Main --> Guards["RequireAuth and RequirePerm in guards.tsx"]
  Guards --> Shell["AppShell with navigation"]
  Main --> Login["LoginPage"]
  Shell --> Pages["pages workspace knowledge admin learn developer"]
  Pages --> Hooks["useAsync and usePaged hooks"]
  Pages --> Client["api and apiBlob in api client.ts"]
  Pages --> Stream["streamRunEvents in api sse.ts"]
  Login --> Auth["AuthProvider in AuthContext.tsx"]
  Auth --> Session[("sessionStorage token and user")]
  Client --> Session
  Client --> Proxy["Vite dev and preview proxy vite.config.ts"]
  Stream --> Proxy
  Proxy --> API["Platform API ch26 at API_PROXY_TARGET"]
  Container["Dockerfile vite preview port 5173"] -.-> Proxy
```

Source: [`docs/architecture.md`](docs/architecture.md)

### Request flow

```mermaid
sequenceDiagram
  participant U as "User"
  participant P as "PlaygroundPage"
  participant Api as "api client api"
  participant S as "streamRunEvents"
  participant Proxy as "Vite proxy"
  participant Plat as "Platform API ch26"
  U->>P: submit message and collection ids
  P->>Api: POST v1 agents id runs with Idempotency-Key
  Api->>Proxy: fetch with Bearer token
  Proxy->>Plat: forward request
  Plat-->>Proxy: 202 run
  Proxy-->>P: run status queued
  P->>S: follow run id with after cursor
  S->>Proxy: GET v1 runs id events stream
  Plat-->>S: SSE frames with id event_type data
  S-->>P: onEvent updates timeline and status
  Note over P,S: reconnects use after cursor up to 8 times
  S-->>P: terminal event name
  P->>Api: GET v1 runs id if stream had no terminal frame
  P-->>U: answer and citations
```

Source: [`docs/request-flow.md`](docs/request-flow.md)

### Agentic flow

```mermaid
stateDiagram-v2
  [*] --> SignedOut
  SignedOut --> SigningIn : submit login form
  SigningIn --> SignedOut : error shown
  SigningIn --> SignedIn : token and user stored in sessionStorage
  SignedIn --> Submitting : start run with Idempotency-Key
  Submitting --> Streaming : 202 run accepted
  Submitting --> SignedIn : error shown
  Streaming --> WaitingApproval : run.waiting_approval
  WaitingApproval --> Streaming : run resumes after decision
  Streaming --> Reconnecting : stream error or closed without terminal
  Reconnecting --> Streaming : retry with after cursor
  Reconnecting --> Finished : retries exhausted then run record read
  Streaming --> Finished : run.succeeded or run.failed or run.cancelled
  Finished --> SignedIn : show answer and citations
  SignedIn --> SignedOut : logout or 401 unauthorized event
```

Source: [`docs/agentic-flow.md`](docs/agentic-flow.md)

### MCP and agent invocations

```mermaid
sequenceDiagram
  participant Ap as "ApprovalsPage"
  participant Api as "api client api"
  participant Plat as "Platform API approvals route ch26"
  participant Run as "AgentRuntime resume ch26"
  Ap->>Api: GET v1 approvals status pending
  Api->>Plat: list request needs approvals decide permission
  Plat-->>Ap: items with tool name risk and expiry
  Ap->>Api: POST v1 approvals id decision with approve or reject and reason
  Api->>Plat: decision request
  Plat->>Plat: 403 when the caller requested this approval
  Plat->>Run: resume run with decision if status is waiting_approval
  Plat-->>Ap: updated approval
  Ap->>Ap: toast and reload list
```

Source: [`docs/mcp-agent-invocations.md`](docs/mcp-agent-invocations.md)

## What the app contains

- Workspace: dashboard, agent catalogue and editor, playground (streamed run events), run timeline, approvals.
- Knowledge base: documents and search, term glossary, About this Project, Tools & Frameworks, Code Explainer.
- Administration: MCP tools, policies, memory, connectors, tenant and quotas, audit, evaluations, observability.
- Learn: Check My Understanding, with at least 7 questions in each of 8 sets.
- API reference: the platform's endpoints, rendered from the OpenAPI document.

## Pages

- `src/pages/AboutPage.tsx`
- `src/pages/AgentCataloguePage.tsx`
- `src/pages/AgentEditorPage.tsx`
- `src/pages/ApiReferencePage.tsx`
- `src/pages/ApprovalsPage.tsx`
- `src/pages/AuditPage.tsx`
- `src/pages/CodeExplainerPage.tsx`
- `src/pages/ConnectorsPage.tsx`
- `src/pages/DashboardPage.tsx`
- `src/pages/DocumentsPage.tsx`
- `src/pages/EvaluationsPage.tsx`
- `src/pages/GlossaryPage.tsx`
- `src/pages/LearnPage.tsx`
- `src/pages/LoginPage.tsx`
- `src/pages/McpToolsPage.tsx`
- `src/pages/MemoryPage.tsx`
- `src/pages/NotFoundPage.tsx`
- `src/pages/ObservabilityPage.tsx`
- `src/pages/PlaygroundPage.tsx`
- `src/pages/PoliciesPage.tsx`
- `src/pages/RunDetailPage.tsx`
- `src/pages/RunTimelinePage.tsx`
- `src/pages/TenantPage.tsx`
- `src/pages/ToolsFrameworksPage.tsx`

## Run

```bash
npm ci
npm run dev        # development server
npm test          # unit tests with the coverage gate (85% lines and statements, 75% branches)
npm run build     # type-check and production build
```

## Configuration

In the container, `API_PROXY_TARGET` points the UI's `/api` proxy at the platform API (default `http://api:8000` in the compose file).

## Container

`Dockerfile` builds the production bundle and serves it with `vite preview` on port 5173. `.dockerignore` excludes `node_modules` and `dist`.

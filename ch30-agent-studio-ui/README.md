# ch30-agent-studio-ui

**Book chapter 30: Enterprise Agent Platform APIs, Developer Experience and Self-Service.** Agent Studio: React 18, TypeScript and Vite control-plane UI. It talks to the platform API only.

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

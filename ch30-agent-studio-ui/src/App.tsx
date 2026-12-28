import { Route, Routes } from 'react-router-dom';
import { RequireAuth, RequirePerm } from './auth/guards';
import { AppShell } from './components/AppShell';
import { LoginPage } from './pages/LoginPage';
import { DashboardPage } from './pages/workspace/DashboardPage';
import { AgentCataloguePage } from './pages/workspace/AgentCataloguePage';
import { AgentEditorPage } from './pages/workspace/AgentEditorPage';
import { PlaygroundPage } from './pages/workspace/PlaygroundPage';
import { RunTimelinePage } from './pages/workspace/RunTimelinePage';
import { RunDetailPage } from './pages/workspace/RunDetailPage';
import { ApprovalsPage } from './pages/workspace/ApprovalsPage';
import { DocumentsPage } from './pages/knowledge/DocumentsPage';
import { GlossaryPage } from './pages/knowledge/GlossaryPage';
import { AboutPage } from './pages/knowledge/AboutPage';
import { ToolsFrameworksPage } from './pages/knowledge/ToolsFrameworksPage';
import { CodeExplainerPage } from './pages/knowledge/CodeExplainerPage';
import { McpToolsPage } from './pages/admin/McpToolsPage';
import { PoliciesPage } from './pages/admin/PoliciesPage';
import { MemoryPage } from './pages/admin/MemoryPage';
import { ConnectorsPage } from './pages/admin/ConnectorsPage';
import { TenantPage } from './pages/admin/TenantPage';
import { AuditPage } from './pages/admin/AuditPage';
import { EvaluationsPage } from './pages/admin/EvaluationsPage';
import { ObservabilityPage } from './pages/admin/ObservabilityPage';
import { ApiReferencePage } from './pages/developer/ApiReferencePage';
import { LearnPage } from './pages/learn/LearnPage';
import { NotFoundPage } from './pages/NotFoundPage';

/** Route table. Permission gates here mirror the sidebar; the API still enforces them. */
export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        element={
          <RequireAuth>
            <AppShell />
          </RequireAuth>
        }
      >
        <Route index element={<DashboardPage />} />
        <Route path="agents" element={<RequirePerm permission="agents:read"><AgentCataloguePage /></RequirePerm>} />
        <Route path="agents/:id" element={<RequirePerm permission="agents:read"><AgentEditorPage /></RequirePerm>} />
        <Route path="playground" element={<RequirePerm permission="runs:create"><PlaygroundPage /></RequirePerm>} />
        <Route path="runs" element={<RequirePerm permission="runs:read"><RunTimelinePage /></RequirePerm>} />
        <Route path="runs/:id" element={<RequirePerm permission="runs:read"><RunDetailPage /></RequirePerm>} />
        <Route path="approvals" element={<ApprovalsPage />} />

        <Route path="knowledge" element={<RequirePerm permission="knowledge:read"><DocumentsPage /></RequirePerm>} />
        <Route path="knowledge/glossary" element={<GlossaryPage />} />
        <Route path="knowledge/about" element={<AboutPage />} />
        <Route path="knowledge/tools" element={<ToolsFrameworksPage />} />
        <Route path="knowledge/code" element={<CodeExplainerPage />} />

        <Route path="admin/tools" element={<RequirePerm permission="tools:read"><McpToolsPage /></RequirePerm>} />
        <Route path="admin/policies" element={<RequirePerm permission="policies:read"><PoliciesPage /></RequirePerm>} />
        <Route path="admin/memory" element={<RequirePerm permission="memory:read"><MemoryPage /></RequirePerm>} />
        <Route path="admin/connectors" element={<RequirePerm permission="connectors:manage"><ConnectorsPage /></RequirePerm>} />
        <Route path="admin/tenant" element={<RequirePerm permission="tenants:manage"><TenantPage /></RequirePerm>} />
        <Route path="admin/audit" element={<RequirePerm permission="governance:read"><AuditPage /></RequirePerm>} />
        <Route path="admin/evaluations" element={<RequirePerm permission="evaluations:run"><EvaluationsPage /></RequirePerm>} />
        <Route path="admin/observability" element={<RequirePerm permission="observability:read"><ObservabilityPage /></RequirePerm>} />

        <Route path="api" element={<ApiReferencePage />} />
        <Route path="learn" element={<LearnPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}

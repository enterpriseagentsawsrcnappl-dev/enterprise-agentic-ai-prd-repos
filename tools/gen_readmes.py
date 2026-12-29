"""Generate the README of every chapter repo from the code itself.

Each chapter repo is independent: its only shared package is agentic-core. Chapter modules it
runs from other chapters are bundled (copied) into it; its [tool.coverage.run] omit list names
them, which is how this script tells owned code from bundled code.

Descriptions come from module docstrings; dependencies come from pyproject.toml; test counts come
from pytest --collect-only. Run from the monorepo root folder:  python tools/gen_readmes.py
"""
import ast
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORE = "agentic-core"

CHAPTERS = {
    "agentic-core": (None, "Shared core", "Configuration, database access, the error envelope, observability primitives and pagination shared by every chapter repo."),
    "ch11-agent-runtime-sdk": (11, "Engineering a Production-Grade Agent Runtime", "Framework-neutral agent contracts (`AgentSpec`, `RunContext`, `AgentResult`, budgets, cancellation) and the run event store."),
    "ch12-llm-gateway": (12, "Model Adapters, Structured Generation and Model Routing", "LLM gateway: routing by data classification, retries, fallback to an offline model, token budgets."),
    "ch13-mcp-tool-registry": (13, "Enterprise Tool Engineering and MCP Integration", "MCP tool registry, gateway and transports, the FastMCP servers and their manifest."),
    "ch17-agent-orchestration": (17, "Multi-Agent Orchestration with Strands and LangGraph", "Agent hub: LangGraph agents (research, knowledge assistant), the runtime that runs them, the Strands adapter and approvals."),
    "ch20-workflows": (20, "Enterprise Multi-Agent Workflows, Resilience and Security", "Approval-gated workflow agent, registered by the host with `register_template()`."),
    "ch21-connectors": (21, "Enterprise API and System Integration Patterns", "HTTP JSON connector with an egress allowlist, test-before-enable and sync into the ingestion pipeline."),
    "ch24-knowledge-rag": (24, "Enterprise RAG Pipelines and Data Governance", "Knowledge platform: ingestion (scan, parse, normalise, classify, chunk) and hybrid retrieval with reciprocal rank fusion over pgvector and full-text search."),
    "ch26-platform-api": (26, "Enterprise Agentic AI Platform Architecture on AWS", "FastAPI control plane: routes, schemas, dependencies, the composition root, schema migrations and demo seed data. It is the host for the whole platform."),
    "ch29-infrastructure": (29, "Agent Deployment, CI/CD and Infrastructure as Code", "Azure deployment (Bicep: Container Apps, PostgreSQL with pgvector, Azure OpenAI, Key Vault) and an AWS Terraform reference scaffold."),
    "ch30-agent-studio-ui": (30, "Enterprise Agent Platform APIs, Developer Experience and Self-Service", "Agent Studio: React 18, TypeScript and Vite control-plane UI. It talks to the platform API only."),
    "ch32-identity": (32, "Agent Identity, Authentication and Delegated Authorization", "JWT issuance and verification, PBKDF2 password hashing, RBAC roles and clearance, and rate limiting."),
    "ch33-policy": (33, "Tool Security, MCP Security and Runtime Enforcement", "OPA decision client (fails closed when OPA is unavailable) and the Rego policy with its tests."),
    "ch37-agent-memory": (37, "Short-Term, Long-Term and Episodic Agent Memory", "Scoped, redacted and relevance-ranked agent memory with a retention purge."),
    "ch38-embeddings-vector": (38, "Semantic Memory, Vector Databases and Knowledge Retrieval", "Embedding providers (local hash for offline work, Azure OpenAI when configured) and vector helpers for pgvector."),
    "ch42-evaluation": (42, "Agent Evaluation, Benchmarking and Quality Engineering", "Golden-set evaluation harness: scoring, the quality gate and the evaluation datasets."),
    "ch43-observability": (43, "Distributed Tracing and Observability for Multi-Agent Systems", "Metrics summary (KPIs, latency percentiles, per-agent and per-model breakdowns, timeseries) and the run trace built from the event store."),
    "ch53-governance": (53, "Risk Management, Compliance and Auditability", "Append-only audit log with keyset pagination and CSV export."),
    "ch57-reference-apps": (57, "Building the EAIP Reference Implementation on AWS", "Reference application catalogue: threat model, architecture, eval suite and runbook for each app."),
}

EXTRA = {
    "ch13-mcp-tool-registry": (
        "## Host integration\n\n"
        "`knowledge.search` needs a knowledge service. The host calls "
        "`agentic.mcp.servers.knowledge_server.bind_knowledge_service(service)` at start-up. Until then the tool "
        "refuses to run. The platform API (ch26) does this in `agentic/platform/container.py`.\n"
    ),
    "ch26-platform-api": (
        "## Run with Docker Compose\n\n"
        "Run from the monorepo root folder. The compose file starts Postgres 16 with pgvector, Redis, OPA, the API and the UI:\n\n"
        "```bash\ndocker compose up --build\n```\n\n"
        "Host ports: API `28000`, UI `25173`, Postgres `25432`, Redis `26379`, OPA `28181`. Postgres applies the files in "
        "`database/migrations` on first start. `DEMO_SEED=true` loads the demo tenant and users. The demo password is a "
        "documented local credential; change it before any other use.\n"
    ),
}

ADR_REF = re.compile(r"\s*\((?:[^()]*\bADR-\d+[^()]*)\)|\s*\bADR-\d+(?:,\s*ADR-\d+)*:?")


def strip_refs(text: str) -> str:
    """Remove ADR identifiers from the README text."""
    text = ADR_REF.sub("", text)
    return re.sub(r"\s+([.,;:])", r"\1", text).replace(" ;", ";").strip()


def chapter_repos() -> list[str]:
    return sorted(p.name for p in ROOT.iterdir() if (p / "agentic").is_dir() and p.name != CORE)


def omitted(repo: Path) -> set[str]:
    """Files this repo bundles from other chapters (listed in [tool.coverage.run] omit)."""
    data = tomllib.loads((repo / "pyproject.toml").read_text())
    return set(data.get("tool", {}).get("coverage", {}).get("run", {}).get("omit", []))


def owner_of(path: str) -> str:
    """The chapter repo that owns `path`: the one that has it and does not bundle it."""
    for r in chapter_repos():
        if (ROOT / r / path).exists() and path not in omitted(ROOT / r):
            return r
    return "?"


def module_rows(repo: Path) -> list[tuple[str, str]]:
    rows = []
    for f in sorted((repo / "agentic").rglob("*.py")):
        if f.name == "__init__.py":
            continue
        doc = ast.get_docstring(ast.parse(f.read_text())) or ""
        first = doc.strip().splitlines()[0] if doc.strip() else ""
        rows.append((str(f.relative_to(repo)), strip_refs(first)))
    return rows


def test_count(repo: Path) -> int | None:
    if not (repo / "tests").exists():
        return None
    try:
        out = subprocess.run(
            [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", "tests/unit"],
            cwd=repo, capture_output=True, text=True, timeout=300,
        ).stdout
        m = re.search(r"(\d+) tests? collected", out)
        return int(m.group(1)) if m else None
    except Exception:
        return None


def third_party(repo: Path) -> list[str]:
    data = tomllib.loads((repo / "pyproject.toml").read_text())
    return [d for d in data["project"].get("dependencies", []) if not re.match(r"(agentic-core|ch\d\d-)", d)]


DIAGRAM_DOCS = [
    ("architecture.md", "Architecture"),
    ("request-flow.md", "Request flow"),
    ("agentic-flow.md", "Agentic flow"),
    ("mcp-agent-invocations.md", "MCP and agent invocations"),
]


def diagrams_section(repo: Path) -> str:
    """The 'Architecture and flow diagrams' section: each mermaid block from docs/, with a link to its file."""
    if not all((repo / "docs" / f).exists() for f, _ in DIAGRAM_DOCS):
        return ""
    parts = ["## Architecture and flow diagrams\n"]
    for fname, label in DIAGRAM_DOCS:
        text = (repo / "docs" / fname).read_text()
        block = re.search(r"```mermaid\n(.*?)```", text, re.S).group(1)
        parts.append(f"### {label}\n\n```mermaid\n{block}```\n\nSource: [`docs/{fname}`](docs/{fname})\n")
    return "\n".join(parts)


def header(repo: Path, chapter, title, summary) -> str:
    if chapter is None:
        return f"# {repo.name}\n\n**Shared core.** {summary}\n"
    return f"# {repo.name}\n\n**Book chapter {chapter}: {title}.** {summary}\n"


def python_readme(repo: Path, chapter, title, summary) -> str:
    bundled = omitted(repo)
    rows = module_rows(repo)
    tp = third_party(repo)
    n_tests = test_count(repo)
    parts = [header(repo, chapter, title, summary), diagrams_section(repo)]
    parts.append("## Contents\n\n| File | Purpose |\n|---|---|")
    parts += [f"| `{path}` | {purpose or '-'} |" for path, purpose in rows if path not in bundled]
    parts.append("")
    parts.append("## Shared package\n\n`agentic-core` is the only shared package. This repo has no other chapter dependency.\n")
    if bundled:
        parts.append(
            "## Bundled from other chapters\n\n"
            "These modules are copies of the owning repo's files, so this repo runs without it. "
            "Coverage omits them: they are tested in the owning repo. Update a copy when the owner changes.\n\n"
            "| File | Owned by |\n|---|---|\n"
            + "\n".join(f"| `{path}` | `{owner_of(path)}` |" for path in sorted(bundled)) + "\n"
        )
    if tp:
        parts.append("## Third-party dependencies (pinned)\n\n" + "\n".join(f"- `{d}`" for d in tp) + "\n")
    parts.append(
        "## Install\n\nThis repo installs on its own, with `agentic-core` alongside it. Run from the monorepo root folder:\n\n```bash\n"
        f"pip install -e agentic-core\npip install -e {repo.name}\n```\n"
    )
    if n_tests is not None:
        parts.append(f"## Tests\n\n{n_tests} unit tests in `tests/unit/`.\n\n```bash\ncd {repo.name}\npytest tests/unit\n"
                     f"pytest tests/unit --cov=agentic --cov-report=term-missing   # line coverage\n```\n")
    else:
        parts.append("## Tests\n\nNo unit tests in this repo yet.\n")
    parts.append("## Namespace\n\nPython namespace `agentic.*` (PEP 420). This repo ships the modules under its own `agentic/` subpackage, plus the bundled copies listed above.\n")
    if repo.name in EXTRA:
        parts.append(EXTRA[repo.name])
    return "\n".join(parts)


def ui_readme(repo: Path, chapter, title, summary) -> str:
    pages = sorted(p.name for p in (repo / "src" / "pages").rglob("*.tsx") if ".test." not in p.name)
    parts = [header(repo, chapter, title, summary), diagrams_section(repo)]
    parts.append("## What the app contains\n\n"
                 "- Workspace: dashboard, agent catalogue and editor, playground (streamed run events), run timeline, approvals.\n"
                 "- Knowledge base: documents and search, term glossary, About this Project, Tools & Frameworks, Code Explainer.\n"
                 "- Administration: MCP tools, policies, memory, connectors, tenant and quotas, audit, evaluations, observability.\n"
                 "- Learn: Check My Understanding, with at least 7 questions in each of 8 sets.\n"
                 "- API reference: the platform's endpoints, rendered from the OpenAPI document.\n")
    parts.append("## Pages\n\n" + "\n".join(f"- `src/pages/{p}`" for p in pages) + "\n")
    parts.append("## Run\n\n```bash\nnpm ci\nnpm run dev        # development server\nnpm test          # unit tests with the coverage gate (85% lines and statements, 75% branches)\nnpm run build     # type-check and production build\n```\n")
    parts.append("## Configuration\n\nIn the container, `API_PROXY_TARGET` points the UI's `/api` proxy at the platform API (default `http://api:8000` in the compose file).\n")
    parts.append("## Container\n\n`Dockerfile` builds the production bundle and serves it with `vite preview` on port 5173. `.dockerignore` excludes `node_modules` and `dist`.\n")
    return "\n".join(parts)


def infra_readme(repo: Path, chapter, title, summary) -> str:
    tf = sorted(str(p.relative_to(repo)) for p in (repo / "terraform").rglob("*.tf"))
    parts = [header(repo, chapter, title, summary), diagrams_section(repo)]
    parts.append("## Contents\n\n"
                 "- `azure/main.bicep`: the Azure deployment. Container Apps (API with an OPA sidecar), a migration job, PostgreSQL Flexible Server 16 with pgvector allow-listed, Azure OpenAI (`gpt-4o-mini` and `text-embedding-3-small`), Azure Cache for Redis, Key Vault, Azure Container Registry and Log Analytics.\n"
                 "- `azure/main.parameters.example.json`: parameter example. Secrets are supplied at deploy time, never stored in the file.\n"
                 "- `azure/README.md`: deployment and rollback guide.\n"
                 "- `terraform/`: an AWS reference scaffold (VPC network module and a dev environment). It is not used by the Azure path.\n")
    parts.append("## Files\n\n" + "\n".join(f"- `{f}`" for f in tf) + "\n")
    parts.append("## Validate\n\n```bash\nbicep build azure/main.bicep\nbicep lint azure/main.bicep\ncd terraform/environments/dev\nterraform init -backend=false\nterraform validate\n```\n")
    parts.append("## Deploy\n\nFollow `azure/README.md`. The template has not been deployed to a live subscription from this repository.\n")
    return "\n".join(parts)


def main():
    for repo_name, (chapter, title, summary) in CHAPTERS.items():
        repo = ROOT / repo_name
        if not repo.exists():
            print("missing", repo_name)
            continue
        if repo_name == "ch30-agent-studio-ui":
            text = ui_readme(repo, chapter, title, summary)
        elif repo_name == "ch29-infrastructure":
            text = infra_readme(repo, chapter, title, summary)
        else:
            text = python_readme(repo, chapter, title, summary)
        (repo / "README.md").write_text(text)
        print("wrote", repo_name)


if __name__ == "__main__":
    main()

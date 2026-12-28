"""Idempotent demo seed: tenants, users, collections, sample documents, published agents and a connector.

Runs only when DEMO_SEED=true (default for local compose). All data is synthetic.
Demo accounts (password from DEMO_PASSWORD, default Demo#2026):
  alice  platform_admin     acme
  dev    agent_developer    acme
  sec    security_admin     acme
  biz    business_user      acme
  sre    sre                acme
  eve    business_user      globex   (cross-tenant isolation checks)
"""

from __future__ import annotations

import json
from pathlib import Path

from agentic.platform.container import Container
from agentic.core.observability.logging import get_logger
from agentic.identity.auth import hash_password

log = get_logger(__name__)

TENANTS = [("acme", "Acme Corp"), ("globex", "Globex Corp")]
USERS = [
    ("alice", "Alice Admin", "acme", ["platform_admin"]),
    ("dev", "Dana Developer", "acme", ["agent_developer"]),
    ("sec", "Sam Security", "acme", ["security_admin"]),
    ("biz", "Bea Business", "acme", ["business_user"]),
    ("sre", "Sid SRE", "acme", ["sre"]),
    ("eve", "Eve Globex", "globex", ["business_user"]),
]
# File name -> collection name. Restricted/confidential files stay hidden from lower clearances.
DOCS = {
    "employee-handbook.md": "Employee Handbook",
    "expense-policy.txt": "Employee Handbook",
    "travel-policy.docx": "Employee Handbook",
    "benefits-summary.pdf": "Employee Handbook",
    "incident-runbook.html": "Operations",
    "product-faq.md": "Operations",
    "security-policy.md": "Security and Compliance",
    "restricted-compensation.txt": "Security and Compliance",
}
AGENTS = [
    ("research-assistant", "Answers multi-part research questions with citations.", "langgraph", "research"),
    ("enterprise-workflow-agent", "Triages service-desk requests; actions need approval.", "langgraph", "workflow"),
    ("knowledge-assistant", "Answers employee questions from approved knowledge.", "langgraph", "knowledge"),
    ("knowledge-assistant-strands", "The knowledge template running on the Strands adapter.", "strands", "knowledge"),
]


def seed_demo(c: Container) -> None:
    from agentic.agents.registry import default_configuration

    db = c.db
    samples = Path(c.settings.samples_dir) / "docs"
    if db.fetch_one("SELECT 1 FROM tenants WHERE slug = 'acme'") is not None:
        log.info("demo data already present; skipping seed")
        return
    tenant_ids: dict[str, str] = {}
    for slug, name in TENANTS:
        row = db.fetch_one("INSERT INTO tenants (slug, name) VALUES (%s, %s) RETURNING id", (slug, name))
        tenant_ids[slug] = str(row["id"])
        db.execute("INSERT INTO tenant_settings (tenant_id) VALUES (%s) ON CONFLICT DO NOTHING", (tenant_ids[slug],))

    password = c.settings.demo_password.get_secret_value()
    password_hash = hash_password(password)
    for username, display, tenant, roles in USERS:
        db.execute(
            "INSERT INTO users (tenant_id, username, display_name, password_hash, roles) VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (username) DO NOTHING",
            (tenant_ids[tenant], username, display, password_hash, roles),
        )

    acme = tenant_ids["acme"]
    collection_ids: dict[str, str] = {}
    for name in sorted(set(DOCS.values())):
        row = db.fetch_one(
            "INSERT INTO knowledge_collections (tenant_id, name, embedding_model, embedding_dimensions) "
            "VALUES (%s, %s, 'pending', %s) RETURNING id",
            (acme, name, c.settings.embedding_dimensions),
        )
        collection_ids[name] = str(row["id"])
    for file_name, collection in DOCS.items():
        path = samples / file_name
        if path.exists():
            c.knowledge.ingest(tenant_id=acme, actor_id="seed", collection_id=collection_ids[collection],
                               file_name=file_name, data=path.read_bytes(), source_uri=f"sample://{file_name}")
    # Collections record the embedder that actually indexed them.
    from agentic.embeddings.embeddings import embedder_model_name

    db.execute("UPDATE knowledge_collections SET embedding_model = %s WHERE tenant_id = %s",
               (embedder_model_name(c.knowledge.embedder), acme))

    for name, description, framework, template in AGENTS:
        config = default_configuration(template)
        config["knowledge_collection_ids"] = list(collection_ids.values()) if template != "workflow" else []
        db.execute(
            """INSERT INTO agents (tenant_id, name, description, framework, template, configuration, status, version,
                                   approved_by, approved_at)
               VALUES (%s, %s, %s, %s, %s, %s::jsonb, 'active', 1, 'seed', now())""",
            (acme, name, description, framework, template, json.dumps(config)),
        )

    db.execute(
        """INSERT INTO connectors (tenant_id, name, kind, status, config, collection_id)
           VALUES (%s, 'acme-kb-sync-demo', 'http_json', 'configured', %s::jsonb, %s)""",
        (acme, json.dumps({"base_url": c.settings.demo_connector_base_url, "path": "/v1/connectors/sample-feed",
                                          "allowlisted_hosts": ["api", "localhost"]}),
         collection_ids["Employee Handbook"]),
    )
    log.info("demo data seeded: %d documents", len(DOCS))

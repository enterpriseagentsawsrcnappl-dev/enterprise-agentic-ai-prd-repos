"""Idempotent demo seed (bootstrap.py), run against the fake database and the repo's synthetic samples."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from agentic.embeddings.embeddings import build_embedder
from agentic.platform import bootstrap
from tests.unit.platform_fakes import COLLECTION_ID, TENANT_ID

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def seeded_container(container, settings, db):
    """A container whose knowledge service is real-enough: the embedder is the local hash embedder."""
    container.settings = settings.model_copy(update={"samples_dir": str(REPO_ROOT / "samples")})
    container.knowledge = MagicMock()
    container.knowledge.embedder = build_embedder(container.settings)
    db.on("INSERT INTO tenants", {"id": TENANT_ID})
    db.on("INSERT INTO knowledge_collections", {"id": COLLECTION_ID})
    return container


def test_seed_is_skipped_when_demo_tenant_already_exists(seeded_container, db):
    db.on("SELECT 1 FROM tenants WHERE slug = 'acme'", {"?column?": 1})
    bootstrap.seed_demo(seeded_container)
    assert not db.executed("INSERT INTO")
    seeded_container.knowledge.ingest.assert_not_called()


def test_seed_creates_tenants_users_collections_documents_agents_and_connector(seeded_container, db):
    bootstrap.seed_demo(seeded_container)

    tenant_inserts = [q for q in db.queries if "INSERT INTO tenants" in q[1]]
    assert [q[2] for q in tenant_inserts] == [("acme", "Acme Corp"), ("globex", "Globex Corp")]
    assert len(db.executed("INSERT INTO tenant_settings")) == 2

    users = db.executed("INSERT INTO users")
    assert len(users) == len(bootstrap.USERS)
    usernames = {q[2][1] for q in users}
    assert {"alice", "dev", "sec", "biz", "sre", "eve"} == usernames
    # Passwords are stored as PBKDF2 hashes, never in clear text.
    assert all(q[2][3].startswith("pbkdf2_sha256$") and "Demo#2026" not in q[2][3] for q in users)

    collections = [q for q in db.queries if "INSERT INTO knowledge_collections" in q[1]]
    assert len(collections) == len({*bootstrap.DOCS.values()})

    ingested = seeded_container.knowledge.ingest.call_args_list
    assert len(ingested) == len(bootstrap.DOCS)
    first = ingested[0].kwargs
    assert first["actor_id"] == "seed" and first["tenant_id"] == TENANT_ID
    assert first["source_uri"] == f"sample://{first['file_name']}"
    assert first["data"]

    assert db.executed("UPDATE knowledge_collections SET embedding_model")
    agents = db.executed("INSERT INTO agents")
    assert len(agents) == len(bootstrap.AGENTS)
    connector = db.executed("INSERT INTO connectors")
    assert len(connector) == 1 and connector[0][2][0] == TENANT_ID


def test_seed_skips_documents_missing_from_samples(seeded_container, db, tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "product-faq.md").write_bytes(b"# FAQ")
    seeded_container.settings = seeded_container.settings.model_copy(update={"samples_dir": str(tmp_path)})
    bootstrap.seed_demo(seeded_container)
    ingested = seeded_container.knowledge.ingest.call_args_list
    assert [c.kwargs["file_name"] for c in ingested] == ["product-faq.md"]


def test_workflow_agent_gets_no_knowledge_collections(seeded_container, db):
    bootstrap.seed_demo(seeded_container)
    import json

    by_name = {q[2][1]: q for q in db.executed("INSERT INTO agents")}
    workflow = json.loads(by_name["enterprise-workflow-agent"][2][5])
    knowledge = json.loads(by_name["knowledge-assistant"][2][5])
    assert workflow["knowledge_collection_ids"] == []
    assert knowledge["knowledge_collection_ids"]


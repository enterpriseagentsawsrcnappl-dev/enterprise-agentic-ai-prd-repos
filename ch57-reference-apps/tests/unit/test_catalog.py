from pathlib import Path

import pytest

from agentic.reference.catalog import REFERENCE_APPS

REPO_ROOT = Path(__file__).resolve().parents[2]
REQUIRED_KEYS = {
    "id", "name", "template", "description", "threat_model", "architecture",
    "eval_suite", "runbook", "status",
}
KNOWN_TEMPLATES = {"research", "workflow", "knowledge"}  # matches AgentSpec.template in agent_sdk contracts


def test_catalogue_is_non_empty_and_every_app_has_required_keys():
    assert REFERENCE_APPS, "catalogue must list at least one reference app"
    for app in REFERENCE_APPS:
        missing = REQUIRED_KEYS - app.keys()
        assert not missing, f"{app.get('id')} is missing {sorted(missing)}"


def test_app_ids_are_unique_and_kebab_case():
    ids = [app["id"] for app in REFERENCE_APPS]
    assert len(ids) == len(set(ids))
    for app_id in ids:
        assert app_id == app_id.lower() and " " not in app_id and app_id.strip() == app_id


@pytest.mark.parametrize("app", REFERENCE_APPS, ids=lambda a: a["id"])
def test_app_uses_known_agent_template(app):
    assert app["template"] in KNOWN_TEMPLATES


@pytest.mark.parametrize("app", REFERENCE_APPS, ids=lambda a: a["id"])
def test_app_has_threat_model_architecture_and_runbook(app):
    for key in ("threat_model", "architecture", "runbook"):
        assert isinstance(app[key], list) and app[key], f"{app['id']}.{key} must be a non-empty list"
        assert all(isinstance(item, str) and item.strip() for item in app[key])


@pytest.mark.parametrize("app", REFERENCE_APPS, ids=lambda a: a["id"])
def test_app_declares_eval_suite_and_reference_status(app):
    assert app["eval_suite"] and isinstance(app["eval_suite"], str)
    assert app["status"] == "reference"


# Eval suite datasets are bundled in this repo (copies of ch42-evaluation/evals/datasets).
EVAL_DATASETS_DIR = REPO_ROOT / "evals" / "datasets"


def test_eval_suites_exist_in_bundled_datasets():
    assert EVAL_DATASETS_DIR.is_dir(), f"missing {EVAL_DATASETS_DIR}"
    names = {p.stem for p in EVAL_DATASETS_DIR.glob("*.json")}
    for app in REFERENCE_APPS:
        assert app["eval_suite"] in names, f"{app['id']} references missing suite {app['eval_suite']}"


def test_catalogue_exposes_no_secret_looking_values():
    banned = ("password", "api_key", "secret=", "token=")
    for app in REFERENCE_APPS:
        blob = " ".join(str(v) for v in app.values()).lower()
        assert not any(word in blob for word in banned), app["id"]

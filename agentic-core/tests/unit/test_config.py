import pytest
from pydantic import ValidationError

from agentic.core import config
from agentic.core.config import Settings, get_settings


@pytest.fixture(autouse=True)
def _isolate(tmp_path, monkeypatch):
    # Run from an empty directory so no stray .env file is picked up.
    monkeypatch.chdir(tmp_path)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_defaults_are_local_development_values():
    s = Settings(_env_file=None)
    assert s.environment == "local"
    assert s.opa_timeout_s == 1.0
    assert s.llm_provider == "offline"
    assert s.embedding_dimensions == 1536
    assert s.max_steps == 8
    assert s.allow_private_egress is False


def test_environment_variables_override_defaults(monkeypatch):
    monkeypatch.setenv("OPA_TIMEOUT_S", "2.5")
    monkeypatch.setenv("MAX_STEPS", "3")
    monkeypatch.setenv("LLM_PROVIDER", "azure_openai")
    s = Settings(_env_file=None)
    assert s.opa_timeout_s == 2.5
    assert s.max_steps == 3
    assert s.llm_provider == "azure_openai"


def test_invalid_literal_value_is_rejected(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "unknown-provider")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_secrets_are_masked_in_repr():
    s = Settings(_env_file=None)
    assert "local-dev-only-secret" not in str(s.jwt_secret)
    assert "local-dev-only-secret" not in repr(s)
    assert s.jwt_secret.get_secret_value().startswith("local-dev-only-secret")


def test_get_settings_is_cached_and_reads_environment(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "staging")
    first = get_settings()
    second = get_settings()
    assert first is second
    assert first.environment == "staging"


def test_settings_loaded_from_env_file(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("ENVIRONMENT=from-file\nTOOL_TIMEOUT_S=7.5\n")
    monkeypatch.chdir(tmp_path)
    s = config.Settings()
    assert s.environment == "from-file"
    assert s.tool_timeout_s == 7.5

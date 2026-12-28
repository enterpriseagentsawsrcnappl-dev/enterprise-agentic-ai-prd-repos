"""Runtime configuration.

All values come from environment variables (see infrastructure/docker/docker-compose.yml).
Secrets are never baked into images: production uses Azure Key Vault references
(see infrastructure/azure/main.bicep). Defaults here are for local development only.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "local"
    app_version: str = "1.0.0"

    # Data plane
    database_url: str = "postgresql://agentic:local_dev_only_change_me@localhost:5432/agentic"
    redis_url: str = "redis://localhost:6379/0"

    # Policy decision point (OPA). Fail closed when unreachable.
    opa_url: str = "http://localhost:8181"
    opa_timeout_s: float = 1.0

    # Identity. Local HS256 tokens stand in for Entra ID / Cognito OIDC; the
    # issuer and audience checks are the same ones an OIDC validator performs.
    jwt_secret: SecretStr = SecretStr("local-dev-only-secret-change-me-0123456789")
    jwt_issuer: str = "agentic-platform-local"
    jwt_audience: str = "agent-studio-api"
    jwt_ttl_seconds: int = 3600
    demo_seed: bool = True
    demo_password: SecretStr = SecretStr("Demo#2026")

    # Model and embedding providers
    llm_provider: Literal["offline", "azure_openai"] = "offline"
    embedding_provider: Literal["local_hash", "azure_openai"] = "local_hash"
    azure_openai_endpoint: str | None = None
    azure_openai_api_key: SecretStr | None = None
    azure_openai_api_version: str = "2024-10-21"
    azure_openai_chat_deployment: str = "gpt-4o-mini"
    azure_openai_embedding_deployment: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536
    llm_cost_per_1k_prompt_usd: float = 0.00015
    llm_cost_per_1k_completion_usd: float = 0.0006

    # Limits
    max_upload_bytes: int = 10 * 1024 * 1024
    worker_threads: int = 4
    tool_timeout_s: float = 5.0
    max_steps: int = 8
    approval_ttl_minutes: int = 60
    run_event_poll_interval_s: float = 0.5
    rate_limit_per_minute_default: int = 120
    demo_connector_base_url: str = "http://api:8000"
    allow_private_egress: bool = False  # demo only: lets http_json connectors reach the compose network

    # Observability
    otel_service_name: str = "agent-api"
    otlp_endpoint: str | None = None

    # Paths
    samples_dir: str = "samples"
    tool_manifest_path: str = "mcp_servers/manifest.json"
    eval_dataset_dir: str = "evals/datasets"

    cors_origins: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()

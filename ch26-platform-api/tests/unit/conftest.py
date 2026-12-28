"""Fixtures for the platform API unit tests: a fake container injected into the real FastAPI app."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agentic.core.config import Settings, get_settings
from agentic.identity.auth import hash_password
from agentic.platform.api.deps import set_container
from agentic.platform.container import Container
from tests.unit.platform_fakes import FakeDB, bearer, build_fake_container


@pytest.fixture(scope="session")
def base_settings() -> Settings:
    return get_settings()


@pytest.fixture
def settings(base_settings: Settings) -> Settings:
    """Real defaults, with the loop and upload limits shrunk so tests stay fast and deterministic."""
    return base_settings.model_copy(update={"run_event_poll_interval_s": 0.0, "max_upload_bytes": 64})


@pytest.fixture
def container(settings: Settings) -> Container:
    return build_fake_container(settings)


@pytest.fixture
def db(container: Container) -> FakeDB:
    return container.db  # type: ignore[return-value]


@pytest.fixture
def client(container: Container) -> Iterator[TestClient]:
    from agentic.platform.api.main import create_app

    set_container(container)
    try:
        yield TestClient(create_app())
    finally:
        set_container(None)


@pytest.fixture
def auth(settings: Settings) -> Callable[..., dict[str, str]]:
    """auth("business_user") -> {"Authorization": "Bearer ..."} for a user holding those roles."""

    def make(*roles: str, **kwargs: Any) -> dict[str, str]:
        return bearer(settings, *roles, **kwargs)

    return make


@pytest.fixture(scope="session")
def demo_password_hash() -> str:
    return hash_password("Demo#2026", salt=b"0123456789abcdef")


@pytest.fixture(autouse=True)
def _reset_container() -> Iterator[None]:
    yield
    set_container(None)

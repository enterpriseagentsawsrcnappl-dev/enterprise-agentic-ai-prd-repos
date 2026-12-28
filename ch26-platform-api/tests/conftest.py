"""Shared test configuration. Unit tests need no services; integration tests need the compose stack."""

import os

import pytest

API_URL = os.environ.get("API_URL", "http://localhost:18000")


def pytest_collection_modifyitems(config, items):
    """Skip integration tests unless INTEGRATION=1 (the stack must be running)."""
    if os.environ.get("INTEGRATION") == "1":
        return
    skip = pytest.mark.skip(reason="set INTEGRATION=1 with the compose stack running")
    for item in items:
        if "integration" in item.keywords:
            item.add_marker(skip)

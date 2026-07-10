from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def deterministic_test_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep tests independent from developer shell and .env provider settings."""
    monkeypatch.setenv("HARNESS_PROVIDER", "fake")

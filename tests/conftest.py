from __future__ import annotations

import os
import shlex
import subprocess

import pytest


@pytest.fixture(autouse=True)
def deterministic_test_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep tests independent from developer shell and .env provider settings."""
    monkeypatch.setenv("HARNESS_PROVIDER", "fake")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    del config
    docker_items = [item for item in items if item.get_closest_marker("docker") is not None]
    if not docker_items:
        return
    command = shlex.split(os.getenv("HARNESS_DOCKER_COMMAND", "docker"))
    try:
        probe = subprocess.run(
            [*command, "info"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        available = probe.returncode == 0
        reason = probe.stderr.strip() or probe.stdout.strip() or "Docker daemon unavailable"
    except (OSError, subprocess.TimeoutExpired) as exc:
        available = False
        reason = str(exc)
    if not available:
        marker = pytest.mark.skip(reason=f"Docker integration unavailable: {reason[:200]}")
        for item in docker_items:
            item.add_marker(marker)

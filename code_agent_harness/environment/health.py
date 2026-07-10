from __future__ import annotations

from dataclasses import dataclass

from code_agent_harness.environment.docker_client import DockerClient


@dataclass(frozen=True)
class HealthCheckResult:
    ok: bool
    message: str


class SandboxHealthCheck:
    def __init__(self, client: DockerClient) -> None:
        self.client = client

    def check(self) -> HealthCheckResult:
        result = self.client.run(["version", "--format", "{{.Server.Version}}"], timeout=10)
        if result.exit_code != 0:
            detail = result.stderr.strip() or result.stdout.strip() or "unknown Docker error"
            return HealthCheckResult(False, f"Docker sandbox unavailable: {detail}")
        return HealthCheckResult(True, "Docker sandbox available.")

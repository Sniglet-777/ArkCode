from __future__ import annotations

import os
from dataclasses import asdict, dataclass
from typing import Literal, cast

SandboxMode = Literal["local", "docker"]
SandboxNetwork = Literal["none", "bridge"]


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class SandboxConfig:
    mode: SandboxMode = "local"
    image: str = "python:3.11-slim"
    network: SandboxNetwork = "none"
    runtime: str = "runc"
    memory: str = "512m"
    cpus: str = "1.0"
    pids_limit: int = 128
    user: str = "1000:1000"
    keep_alive: bool = True
    workdir: str = "/workspace"

    @classmethod
    def from_env(cls) -> SandboxConfig:
        raw_mode = os.getenv("HARNESS_SANDBOX", "local").lower()
        if raw_mode not in {"local", "docker"}:
            raise ValueError("HARNESS_SANDBOX must be 'local' or 'docker'.")
        mode = cast(SandboxMode, raw_mode)

        raw_network = os.getenv("HARNESS_SANDBOX_NETWORK", "none").lower()
        if raw_network not in {"none", "bridge"}:
            raise ValueError("HARNESS_SANDBOX_NETWORK must be 'none' or 'bridge'.")
        network = cast(SandboxNetwork, raw_network)

        return cls(
            mode=mode,
            image=os.getenv("HARNESS_SANDBOX_IMAGE", "python:3.11-slim"),
            network=network,
            runtime=os.getenv("HARNESS_SANDBOX_RUNTIME", "runc"),
            memory=os.getenv("HARNESS_SANDBOX_MEMORY", "512m"),
            cpus=os.getenv("HARNESS_SANDBOX_CPUS", "1.0"),
            pids_limit=int(os.getenv("HARNESS_SANDBOX_PIDS", "128")),
            user=os.getenv("HARNESS_SANDBOX_USER", "1000:1000"),
            keep_alive=_env_bool("HARNESS_SANDBOX_KEEP_ALIVE", True),
            workdir=os.getenv("HARNESS_SANDBOX_WORKDIR", "/workspace"),
        )

    def metadata(self) -> dict[str, object]:
        return asdict(self)

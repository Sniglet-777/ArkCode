"""Harness 配置加载。

从 harness.toml 和环境变量中读取配置。
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from code_agent_harness.environment.sandbox_config import SandboxConfig


@dataclass(frozen=True)
class RuntimeConfig:
    max_turns: int = 30
    max_tool_output_chars: int = 50_000
    default_max_tokens: int = 8_000
    escalated_max_tokens: int = 16_000
    max_retries: int = 3
    max_consecutive_529: int = 2
    base_delay_ms: int = 500


@dataclass(frozen=True)
class WorkspaceConfig:
    root: Path = Path(".")
    allow_write: bool = True


@dataclass(frozen=True)
class PermissionConfig:
    default_shell: str = "ask"
    default_write: str = "allow"
    network: str = "ask"


@dataclass(frozen=True)
class ContextConfig:
    context_limit: int = 120_000
    repo_map_chars: int = 4_000
    keep_recent_tool_results: int = 4
    persist_threshold: int = 30_000
    max_tool_result_budget: int = 200_000


@dataclass(frozen=True)
class LLMConfig:
    provider: str = "fake"
    model: str = "fake-model"
    fallback_model: str = ""
    base_url: str = ""


@dataclass(frozen=True)
class HarnessConfig:
    runtime: RuntimeConfig
    workspace: WorkspaceConfig
    permissions: PermissionConfig
    context: ContextConfig
    llm: LLMConfig
    sandbox: SandboxConfig


def _read_toml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("rb") as handle:
        data = tomllib.load(handle)
    return data


def load_config(root: Path | None = None) -> HarnessConfig:
    base = (root or Path.cwd()).resolve()
    data = _read_toml(base / "harness.toml")

    runtime_data = data.get("runtime", {})
    workspace_data = data.get("workspace", {})
    permission_data = data.get("permissions", {})
    context_data = data.get("context", {})
    llm_data = data.get("llm", {})

    workspace_root = Path(
        os.getenv("HARNESS_WORKSPACE", str(workspace_data.get("root", ".")))
    )
    if not workspace_root.is_absolute():
        workspace_root = base / workspace_root

    return HarnessConfig(
        runtime=RuntimeConfig(
            max_turns=int(os.getenv("HARNESS_MAX_TURNS", runtime_data.get("max_turns", 30))),
            max_tool_output_chars=int(runtime_data.get("max_tool_output_chars", 50_000)),
            default_max_tokens=int(runtime_data.get("default_max_tokens", 8_000)),
            escalated_max_tokens=int(runtime_data.get("escalated_max_tokens", 16_000)),
            max_retries=int(runtime_data.get("max_retries", 3)),
            max_consecutive_529=int(runtime_data.get("max_consecutive_529", 2)),
            base_delay_ms=int(runtime_data.get("base_delay_ms", 500)),
        ),
        workspace=WorkspaceConfig(
            root=workspace_root.resolve(),
            allow_write=bool(workspace_data.get("allow_write", True)),
        ),
        permissions=PermissionConfig(
            default_shell=str(permission_data.get("default_shell", "ask")),
            default_write=str(permission_data.get("default_write", "allow")),
            network=str(permission_data.get("network", "ask")),
        ),
        context=ContextConfig(
            context_limit=int(
                os.getenv("HARNESS_CONTEXT_LIMIT", context_data.get("context_limit", 120_000))
            ),
            repo_map_chars=int(context_data.get("repo_map_chars", 4_000)),
            keep_recent_tool_results=int(context_data.get("keep_recent_tool_results", 4)),
            persist_threshold=int(context_data.get("persist_threshold", 30_000)),
            max_tool_result_budget=int(context_data.get("max_tool_result_budget", 200_000)),
        ),
        llm=LLMConfig(
            provider=os.getenv("HARNESS_PROVIDER", str(llm_data.get("provider", "fake"))),
            model=os.getenv("HARNESS_MODEL", str(llm_data.get("model", "fake-model"))),
            fallback_model=str(llm_data.get("fallback_model", "")),
            base_url=os.getenv("HARNESS_BASE_URL", str(llm_data.get("base_url", ""))),
        ),
        sandbox=SandboxConfig.from_env(),
    )

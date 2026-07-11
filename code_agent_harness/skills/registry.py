from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from code_agent_harness.runtime.execution_scope import ExecutionScope


@dataclass(frozen=True)
class SkillManifest:
    name: str
    description: str
    version: str
    path: Path
    allowed_tools: frozenset[str]
    digest: str


class SkillRegistry:
    _name = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")

    def __init__(self, roots: list[Path], max_chars: int = 50_000) -> None:
        self.roots = [root.resolve() for root in roots]
        self.max_chars = max_chars
        self._skills: dict[str, SkillManifest] = {}

    def scan(self) -> list[SkillManifest]:
        discovered: dict[str, SkillManifest] = {}
        for root in self.roots:
            if not root.exists():
                continue
            for path in sorted(root.rglob("SKILL.md")):
                resolved = path.resolve()
                if root not in resolved.parents:
                    continue
                text = resolved.read_text(encoding="utf-8")
                metadata, _ = self._parse(text)
                name = metadata.get("name", resolved.parent.name)
                if not self._name.fullmatch(name) or name in discovered:
                    continue
                discovered[name] = SkillManifest(
                    name,
                    metadata.get("description", ""),
                    metadata.get("version", "1"),
                    resolved,
                    frozenset(filter(None, metadata.get("allowed_tools", "").split(","))),
                    hashlib.sha256(text.encode()).hexdigest(),
                )
        self._skills = discovered
        return self.catalog()

    def catalog(self) -> list[SkillManifest]:
        return [self._skills[name] for name in sorted(self._skills)]

    def load(self, name: str, scope: ExecutionScope) -> str:
        scope.check_active()
        manifest = self._skills.get(name)
        if manifest is None:
            raise KeyError(f"Unknown skill: {name}")
        if not manifest.allowed_tools.issubset(scope.capabilities):
            raise PermissionError("Skill requests tools outside the execution scope.")
        _, body = self._parse(manifest.path.read_text(encoding="utf-8"))
        return body[: self.max_chars]

    @staticmethod
    def _parse(text: str) -> tuple[dict[str, str], str]:
        if not text.startswith("---\n"):
            return {}, text
        _, header, body = text.split("---", 2)
        metadata: dict[str, str] = {}
        for line in header.splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                metadata[key.strip()] = value.strip()
        return metadata, body.strip()

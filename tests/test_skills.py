from pathlib import Path

import pytest

from code_agent_harness.skills import SkillRegistry
from code_agent_harness.runtime.execution_scope import ExecutionScope


def _scope(tmp_path: Path, capabilities: frozenset[str]) -> ExecutionScope:
    return ExecutionScope("s", "a", tmp_path, capabilities, 5, 5)


def test_skill_catalog_does_not_load_body_and_load_is_by_key(tmp_path: Path) -> None:
    skill = tmp_path / "review" / "SKILL.md"
    skill.parent.mkdir()
    skill.write_text(
        "---\nname: review\ndescription: review code\nallowed_tools: read\n---\nSECRET BODY",
        encoding="utf-8",
    )
    registry = SkillRegistry([tmp_path])

    catalog = registry.scan()

    assert catalog[0].description == "review code"
    assert "SECRET BODY" not in repr(catalog)
    assert registry.load("review", _scope(tmp_path, frozenset({"read"}))) == "SECRET BODY"


def test_skill_cannot_expand_capability(tmp_path: Path) -> None:
    skill = tmp_path / "writer" / "SKILL.md"
    skill.parent.mkdir()
    skill.write_text("---\nname: writer\nallowed_tools: write\n---\nwrite", encoding="utf-8")
    registry = SkillRegistry([tmp_path])
    registry.scan()

    with pytest.raises(PermissionError):
        registry.load("writer", _scope(tmp_path, frozenset({"read"})))


def test_symlink_skill_escape_is_not_scanned(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside-skill"
    outside.mkdir(exist_ok=True)
    (outside / "SKILL.md").write_text("---\nname: bad\n---\nbad", encoding="utf-8")
    (tmp_path / "link").symlink_to(outside, target_is_directory=True)

    assert SkillRegistry([tmp_path]).scan() == []

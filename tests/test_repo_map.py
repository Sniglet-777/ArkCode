from pathlib import Path

from code_agent_harness.context.repo_map import RepoMapBuilder


def test_repo_map_extracts_python_symbols(tmp_path: Path) -> None:
    source = "class Box:\n    pass\n\ndef run(a, b):\n    return a + b\n"
    (tmp_path / "mod.py").write_text(source, encoding="utf-8")

    repo_map = RepoMapBuilder(tmp_path).build()

    assert "class Box" in repo_map
    assert "def run(a, b)" in repo_map

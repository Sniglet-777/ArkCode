from pathlib import Path

import pytest

from code_agent_harness.bootstrap import FeatureSet, HarnessFactory


def test_minimal_factory_keeps_advanced_features_off(tmp_path: Path) -> None:
    harness = HarnessFactory().build(tmp_path)
    assert all(value == "disabled" for value in harness.health().values())


def test_feature_dependencies_fail_closed() -> None:
    with pytest.raises(ValueError, match="teams require"):
        FeatureSet(teams=True).validate()
    with pytest.raises(ValueError, match="autonomy requires"):
        FeatureSet(autonomy=True, agents=True, worktrees=True).validate()


def test_valid_full_feature_set() -> None:
    FeatureSet(
        agents=True,
        skills=True,
        scheduler=True,
        mcp=True,
        worktrees=True,
        teams=True,
        autonomy=True,
    ).validate()

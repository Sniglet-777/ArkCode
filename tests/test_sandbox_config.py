from code_agent_harness.environment.sandbox_config import SandboxConfig


def test_sandbox_config_defaults_to_local_mode(monkeypatch) -> None:
    monkeypatch.delenv("HARNESS_SANDBOX", raising=False)

    config = SandboxConfig.from_env()

    assert config.mode == "local"
    assert config.image == "python:3.11-slim"
    assert config.network == "none"
    assert config.runtime == "runc"
    assert config.memory == "512m"
    assert config.cpus == "1.0"
    assert config.pids_limit == 128
    assert config.user == "1000:1000"
    assert config.keep_alive is True
    assert config.workdir == "/workspace"


def test_sandbox_config_reads_docker_environment(monkeypatch) -> None:
    monkeypatch.setenv("HARNESS_SANDBOX", "docker")
    monkeypatch.setenv("HARNESS_SANDBOX_IMAGE", "python:3.12-slim")
    monkeypatch.setenv("HARNESS_SANDBOX_NETWORK", "bridge")
    monkeypatch.setenv("HARNESS_SANDBOX_RUNTIME", "runsc")
    monkeypatch.setenv("HARNESS_SANDBOX_MEMORY", "1g")
    monkeypatch.setenv("HARNESS_SANDBOX_CPUS", "2.0")
    monkeypatch.setenv("HARNESS_SANDBOX_PIDS", "64")
    monkeypatch.setenv("HARNESS_SANDBOX_USER", "1234:1234")
    monkeypatch.setenv("HARNESS_SANDBOX_KEEP_ALIVE", "false")
    monkeypatch.setenv("HARNESS_SANDBOX_WORKDIR", "/repo")

    config = SandboxConfig.from_env()

    assert config.mode == "docker"
    assert config.image == "python:3.12-slim"
    assert config.network == "bridge"
    assert config.runtime == "runsc"
    assert config.memory == "1g"
    assert config.cpus == "2.0"
    assert config.pids_limit == 64
    assert config.user == "1234:1234"
    assert config.keep_alive is False
    assert config.workdir == "/repo"


def test_sandbox_config_rejects_invalid_mode(monkeypatch) -> None:
    monkeypatch.setenv("HARNESS_SANDBOX", "vm")

    try:
        SandboxConfig.from_env()
    except ValueError as exc:
        assert "HARNESS_SANDBOX must be 'local' or 'docker'" in str(exc)
    else:
        raise AssertionError("Expected invalid sandbox mode to fail")

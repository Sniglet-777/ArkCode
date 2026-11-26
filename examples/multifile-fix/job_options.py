"""Resolve the timeout for a local job."""

DEFAULT_TIMEOUT_SECONDS = 30


def resolve_timeout(project_config: dict[str, int], cli_timeout: int | None = None) -> int:
    if cli_timeout is not None:
        return cli_timeout
    return DEFAULT_TIMEOUT_SECONDS

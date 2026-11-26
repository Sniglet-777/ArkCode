"""Build a job plan from project settings and command-line overrides."""

from job_options import resolve_timeout


def build_job_plan(project_config: dict[str, int], cli_timeout: int | None = None) -> dict[str, int]:
    return {"timeout_seconds": resolve_timeout(project_config)}

from unittest import TestCase

from job_plan import build_job_plan


class JobPlanTests(TestCase):
    def test_cli_timeout_overrides_project_timeout(self) -> None:
        plan = build_job_plan({"timeout_seconds": 45}, cli_timeout=10)
        self.assertEqual(plan["timeout_seconds"], 10)

    def test_builtin_default_when_no_timeout_is_configured(self) -> None:
        plan = build_job_plan({})
        self.assertEqual(plan["timeout_seconds"], 30)

    def test_project_timeout_overrides_builtin_default(self) -> None:
        plan = build_job_plan({"timeout_seconds": 45})
        self.assertEqual(plan["timeout_seconds"], 45)

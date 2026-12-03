"""Tests for the organization's required pull-request policy workflow.

The checker is embedded in the workflow so a ruleset can pin one file by
commit SHA. These tests extract it and exercise it. Standard library only.
"""

import os
import pathlib
import re
import subprocess
import sys
import textwrap
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "org-pr-policy.yml"
TEXT = WORKFLOW.read_text(encoding="utf-8")
SCRIPT_BLOCK = re.search(r"python3 -I - <<'PY'\n(.*?)\n {10}PY\n", TEXT, re.S)
assert SCRIPT_BLOCK, "the embedded checker was not found"
SCRIPT = textwrap.dedent(SCRIPT_BLOCK.group(1))
POLICY = {"__name__": "org_pr_policy"}
exec(compile(SCRIPT, str(WORKFLOW), "exec"), POLICY)
validation_errors = POLICY["validation_errors"]


def run_checker(title, body):
    env = dict(os.environ, PR_TITLE=title, PR_BODY=body)
    return subprocess.run(
        [sys.executable, "-I", "-"], input=SCRIPT, text=True,
        capture_output=True, env=env, check=False,
    )


class CheckerTests(unittest.TestCase):
    def test_accepts_a_conventional_title_and_full_urls(self):
        body = "Part of https://github.com/atrinik/atrinik/issues/357"
        self.assertEqual([], validation_errors("fix(scope): keep links honest", body))

    def test_rejects_a_nonconventional_title(self):
        errors = validation_errors("Keep links honest", "")
        self.assertEqual(1, len(errors))
        self.assertIn("Conventional Commits", errors[0])

    def test_rejects_nonclosing_cross_repository_shorthand(self):
        for prefix in ("Part of", "Refs", "Related:"):
            with self.subTest(prefix=prefix):
                errors = validation_errors("fix: x", prefix + " atrinik/atrinik#357")
                self.assertEqual(1, len(errors))
                self.assertIn("ambiguous nonclosing reference", errors[0])

    def test_allows_closing_shorthand_and_local_references(self):
        body = "Closes atrinik/playtester#24, atrinik/atrinik#357\nRefs #24"
        self.assertEqual([], validation_errors("fix: x", body))

    def test_rejects_shorthand_in_the_title(self):
        errors = validation_errors("fix: follow atrinik/atrinik#357", "")
        self.assertEqual(1, len(errors))
        self.assertIn("PR title uses ambiguous", errors[0])

    def test_runs_as_a_script_with_exit_codes(self):
        self.assertEqual(0, run_checker("feat: ok", "").returncode)
        failed = run_checker("not ok", "Refs a/b#1")
        self.assertEqual(1, failed.returncode)
        self.assertEqual(2, len(failed.stderr.strip().splitlines()))


class WorkflowShapeTests(unittest.TestCase):
    def test_triggers_are_pull_request_and_merge_group_only(self):
        self.assertIn("\non:\n  pull_request:\n", TEXT)
        self.assertIn("\n  merge_group:\n", TEXT)
        self.assertNotIn("pull_request_target:", TEXT)

    def test_job_name_permissions_and_no_checkout(self):
        self.assertIn("    name: Org PR policy\n", TEXT)
        self.assertIn("\npermissions: {}\n", TEXT)
        self.assertNotIn("uses:", TEXT)
        self.assertNotIn("secrets.", TEXT)

    def test_metadata_reaches_the_shell_only_through_env(self):
        run_lines = TEXT.split("run: |", 1)[1]
        self.assertNotIn("${{", run_lines)
        self.assertIn("PR_TITLE: ${{ github.event.pull_request.title }}", TEXT)
        self.assertIn("PR_BODY: ${{ github.event.pull_request.body }}", TEXT)


if __name__ == "__main__":
    unittest.main()

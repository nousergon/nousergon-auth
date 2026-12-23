"""The launcher, and the one rule of the release workflow. Run with the installed wheel's Python:
`python -m unittest discover packaging/tests`."""

import os
import re
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml
from nousergon_auth import __main__ as launcher

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github/workflows"
PUBLISHES = re.compile(r"channel\}?\"?\s+publish\b|\bgh\s+release\s+(create|upload|edit|delete)\b")


class Launcher(unittest.TestCase):
    def serve(self, stored: dict[str, str]) -> dict[str, str]:
        started: list[dict[str, str]] = []
        with (
            patch.dict(os.environ, {"AWS_DEFAULT_REGION": "eu-example-1", "PORT": "4100"}, clear=True),
            patch.object(launcher, "ssm_secret", lambda name, region: stored[name]),
            patch.object(os, "execve", lambda program, argv, env: started.append(env)),
        ):
            launcher.main(["serve", "--node", "/node", "BETTER_AUTH_SECRET=/example/secret"])
        return started[0]

    def test_the_service_starts_with_its_secret_beside_its_other_settings(self) -> None:
        env = self.serve({"/example/secret": "value\n"})
        self.assertEqual((env["BETTER_AUTH_SECRET"], env["PORT"]), ("value", "4100"))

    def test_an_empty_secret_stops_the_start_instead_of_signing_with_nothing(self) -> None:
        with self.assertRaisesRegex(SystemExit, "BETTER_AUTH_SECRET is empty"):
            self.serve({"/example/secret": " "})

    def test_a_check_that_did_nothing_is_not_a_pass(self) -> None:
        with self.assertRaisesRegex(SystemExit, "without its check result"):
            launcher.main(["check", "--node", "/usr/bin/true"])


class Release(unittest.TestCase):
    def test_two_publishes_of_one_commit_cannot_overlap(self) -> None:
        """An immutable release locked with mixed assets could never be published again."""
        found = {
            (path.name, name): job.get("concurrency")
            for path in WORKFLOWS.glob("*.yml")
            for name, job in yaml.safe_load(path.read_text())["jobs"].items()
            if any(PUBLISHES.search(step.get("run", "")) for step in job.get("steps", []))
        }
        group = {"group": "release-${{ github.event.workflow_run.head_sha }}", "cancel-in-progress": False}
        self.assertEqual(found, {("release.yml", "publish"): group})


if __name__ == "__main__":
    unittest.main()

"""The launcher, and the one rule of the release workflow. Run with the installed wheel's Python:
`python -m unittest discover packaging/tests`."""

import contextlib
import io
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml
from nousergon_auth import __main__ as launcher

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github/workflows"
PUBLISHES = re.compile(r"channel\}?\"?\s+publish\b|\bgh\s+release\s+(create|upload|edit|delete)\b")


class Launcher(unittest.TestCase):
    def serve(self, stored: dict[str, str], *parameters: str) -> dict[str, str]:
        started: list[dict[str, str]] = []
        with (
            patch.dict(os.environ, {"AWS_DEFAULT_REGION": "eu-example-1", "PORT": "4100"}, clear=True),
            patch.object(launcher, "ssm_secret", lambda name, region: stored[name]),
            patch.object(os, "execve", lambda program, argv, env: started.append(env)),
        ):
            launcher.main(["serve", "--node", "/node", *(parameters or ("BETTER_AUTH_SECRET=/example/secret",))])
        return started[0]

    def test_the_service_starts_with_its_secret_beside_its_other_settings(self) -> None:
        env = self.serve({"/example/secret": "value\n"})
        self.assertEqual((env["BETTER_AUTH_SECRET"], env["PORT"]), ("value", "4100"))

    def test_an_empty_secret_stops_the_start_instead_of_signing_with_nothing(self) -> None:
        with self.assertRaisesRegex(SystemExit, "BETTER_AUTH_SECRET is empty"):
            self.serve({"/example/secret": " "})

    def test_a_refused_read_names_the_secret_and_not_the_account_or_parameter(self) -> None:
        with self.assertRaises(SystemExit) as stopped:
            self.serve({})  # the KeyError holds the parameter's name, as an AWS error does
        self.assertEqual(stopped.exception.code, "cannot read BETTER_AUTH_SECRET (KeyError)")
        self.assertTrue(stopped.exception.__suppress_context__)

    def test_no_signing_secret_stops_the_start_instead_of_using_the_public_default(self) -> None:
        with self.assertRaisesRegex(SystemExit, "BETTER_AUTH_SECRET is missing"):
            self.serve({"/example/key": "value"}, "RESEND_API_KEY=/example/key")

    def test_a_secret_typed_in_the_wrong_place_is_not_repeated_in_the_journal(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()) as said, self.assertRaises(SystemExit):
            self.serve({}, "BETTER_AUTH_SECRET=typed-value")
        self.assertIn("each parameter is NAME=/parameter", said.getvalue())
        self.assertNotIn("typed-value", said.getvalue())

    def check_with(self, version: str) -> None:
        """Check with a Node.js that says its version and does nothing else."""
        with tempfile.TemporaryDirectory() as folder:
            node = Path(folder) / "node"
            node.write_text(f'#!/bin/sh\n[ "$1" != --version ] || echo {version}\n')
            node.chmod(0o755)
            launcher.main(["check", "--node", str(node)])

    def test_a_check_that_did_nothing_is_not_a_pass(self) -> None:
        with self.assertRaisesRegex(SystemExit, "without its check result"):
            self.check_with("v99.0.0")

    def test_a_node_older_than_package_json_allows_is_refused(self) -> None:
        with self.assertRaisesRegex(SystemExit, "Node.js v24.9.0 is older than >=24."):
            self.check_with("v24.9.0")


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

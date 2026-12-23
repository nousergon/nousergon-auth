"""Start or check the built service.

`nousergon-auth serve --node NODE [NAME=/parameter ...]` reads each parameter from SSM Parameter Store
into the environment variable NAME and then becomes the service: the same process, nothing on disk.
`nousergon-auth check --node NODE` runs the service's own check on a database in memory."""

from __future__ import annotations

import argparse
import os
import subprocess
from pathlib import Path

from krepis.agent_slot.secret_files import ssm_secret

SERVER = str(Path(__file__).with_name("app") / "server.mjs")


def serve(node: str, parameters: list[str]) -> None:
    env = dict(os.environ)
    for pair in parameters:
        name, _, parameter = pair.partition("=")
        env[name] = ssm_secret(parameter, region=env["AWS_DEFAULT_REGION"]).strip()
        if not env[name]:
            raise SystemExit(f"{name} is empty in Parameter Store")
    os.execve(node, [node, SERVER], env)


def check(node: str) -> None:
    env = {"PATH": os.defpath, "AUTH_DATABASE_URL": ":memory:", "BETTER_AUTH_SECRET": "check-" * 8}
    done = subprocess.run([node, SERVER, "--check"], env=env, stdout=subprocess.PIPE, text=True, check=True)
    if "check ok" not in done.stdout.splitlines():  # an exit code of 0 alone would also mean "did nothing"
        raise SystemExit("the service ended without its check result")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="nousergon-auth", description=__doc__)
    _ = parser.add_argument("command", choices=("serve", "check"))
    _ = parser.add_argument("--node", required=True, help="the Node.js program, as an absolute path")
    _ = parser.add_argument("parameters", nargs="*", metavar="NAME=/parameter")
    args = parser.parse_intermixed_args(argv)  # NAME=... comes after --node
    if args.command == "check":
        check(args.node)
    else:
        serve(args.node, args.parameters)


if __name__ == "__main__":
    main()

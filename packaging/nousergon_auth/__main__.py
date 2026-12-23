"""Start or check the built service.

`nousergon-auth serve --node NODE [NAME=/parameter ...]` reads each parameter from SSM Parameter Store
into the environment variable NAME and then becomes the service: the same process, nothing on disk.
`nousergon-auth check --node NODE` runs the service's own check on a database in memory."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from krepis.agent_slot.secret_files import ssm_secret
from krepis.safe_arguments import ArgumentParser

APP = Path(__file__).with_name("app")
SERVER = str(APP / "server.mjs")
PARAMETER = re.compile(r"([A-Z_][A-Z0-9_]*)=(/.+)")


def serve(node: str, parameters: dict[str, str]) -> None:
    env = dict(os.environ)
    for name, parameter in parameters.items():
        try:
            env[name] = ssm_secret(parameter, region=env["AWS_DEFAULT_REGION"]).strip()
        except Exception as error:  # the message of an AWS error names the account, role and parameter
            raise SystemExit(f"cannot read {name} ({type(error).__name__})") from None
        if not env[name]:
            raise SystemExit(f"{name} is empty in Parameter Store")
    if not env.get("BETTER_AUTH_SECRET"):
        raise SystemExit("BETTER_AUTH_SECRET is missing: better-auth would sign with its public default")
    os.execve(node, [node, SERVER], env)


def check(node: str) -> None:
    floor: str = json.loads((APP / "package.json").read_text())["engines"]["node"]
    version = subprocess.run([node, "--version"], stdout=subprocess.PIPE, text=True, check=True).stdout.strip()
    if _numbers(">=", floor) > _numbers("v", version):
        raise SystemExit(f"Node.js {version} is older than {floor}")
    env = {"PATH": os.defpath, "AUTH_DATABASE_URL": ":memory:", "BETTER_AUTH_SECRET": "check-" * 8}
    done = subprocess.run([node, SERVER, "--check"], env=env, stdout=subprocess.PIPE, text=True, check=True)
    if "check ok" not in done.stdout.splitlines():  # an exit code of 0 alone would also mean "did nothing"
        raise SystemExit("the service ended without its check result")


def _numbers(prefix: str, version: str) -> tuple[int, ...]:
    found = re.fullmatch(re.escape(prefix) + r"(\d+)\.(\d+)\.(\d+)", version)
    if not found:
        raise SystemExit(f"cannot compare the Node.js version {version!r}")
    return tuple(int(number) for number in found.groups())


def main(argv: list[str] | None = None) -> None:
    parser = ArgumentParser(prog="nousergon-auth", description=__doc__)
    _ = parser.add_argument("command", choices=("serve", "check"))
    _ = parser.add_argument("--node", required=True, help="the Node.js program, as an absolute path")
    _ = parser.add_argument("parameters", nargs="*", metavar="NAME=/parameter")
    args = parser.parse_intermixed_args(argv)  # NAME=... comes after --node
    pairs = [PARAMETER.fullmatch(pair) for pair in args.parameters]
    parameters = {pair[1]: pair[2] for pair in pairs if pair}
    if len(parameters) != len(pairs):
        parser.refuse("each parameter is NAME=/parameter, and each NAME stands once")
    if args.command == "check":
        check(args.node)
    else:
        serve(args.node, parameters)


if __name__ == "__main__":
    main()

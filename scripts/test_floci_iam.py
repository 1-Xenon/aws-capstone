#!/usr/bin/env python3
"""Run the restricted-role contracts in an isolated IAM-enforced Floci."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILES = [
    ROOT / "compose.floci.yaml",
    ROOT / "compose.floci.iam.yaml",
]


def available_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def compose_command(project_name: str, *arguments: str) -> list[str]:
    command = ["docker", "compose", "--project-name", project_name]
    for path in COMPOSE_FILES:
        command.extend(["--file", str(path)])
    return [*command, *arguments]


def main() -> int:
    project_name = f"aws-capstone-floci-iam-{os.getpid()}"
    port = available_port()
    endpoint = f"http://127.0.0.1:{port}"
    environment = os.environ.copy()
    environment.update(
        FLOCI_DOCKER_NETWORK=f"{project_name}-network",
        FLOCI_PORT=str(port),
        PORTAL_FLOCI_BOOTSTRAP_MODE="adapters",
    )
    print(
        f"Starting IAM-enforced Floci project {project_name} at {endpoint}",
        flush=True,
    )
    try:
        subprocess.run(
            compose_command(
                project_name,
                "up",
                "--detach",
                "--wait",
                "--wait-timeout",
                "90",
                "--no-deps",
                "floci",
            ),
            cwd=ROOT,
            env=environment,
            check=True,
        )
        test_environment = environment.copy()
        test_environment.update(
            AWS_ACCESS_KEY_ID="testing",
            AWS_SECRET_ACCESS_KEY="testing",
            AWS_DEFAULT_REGION="ap-southeast-1",
            FLOCI_ENDPOINT_URL=endpoint,
            FLOCI_IAM_ENFORCEMENT="true",
        )
        with tempfile.TemporaryDirectory(prefix=".floci-iam-", dir=ROOT) as path:
            temporary_path = Path(path)
            return subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "tests/integration/test_floci_iam_enforcement.py",
                    "--basetemp",
                    str(temporary_path / "base"),
                    "-o",
                    f"cache_dir={temporary_path / 'cache'}",
                    *sys.argv[1:],
                ],
                cwd=ROOT,
                env=test_environment,
            ).returncode
    except FileNotFoundError:
        print("Docker Compose is required for IAM enforcement tests.", file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as error:
        print(f"IAM-enforced Floci failed to start: {error}", file=sys.stderr)
        return error.returncode
    finally:
        try:
            subprocess.run(
                compose_command(project_name, "down"),
                cwd=ROOT,
                env=environment,
                check=False,
            )
        except FileNotFoundError:
            pass


if __name__ == "__main__":
    raise SystemExit(main())

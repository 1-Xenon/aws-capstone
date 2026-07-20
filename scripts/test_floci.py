#!/usr/bin/env python3
"""Run pytest against a temporary, Compose-managed Floci instance."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILE = ROOT / "compose.floci.yaml"


def compose_command(project_name: str, *arguments: str) -> list[str]:
    return [
        "docker",
        "compose",
        "--project-name",
        project_name,
        "--file",
        str(COMPOSE_FILE),
        *arguments,
    ]


def main() -> int:
    external_endpoint = os.getenv("FLOCI_ENDPOINT_URL")
    port = os.getenv("FLOCI_PORT", "4566")
    endpoint_url = external_endpoint or f"http://127.0.0.1:{port}"
    managed_container = external_endpoint is None
    project_name = os.getenv(
        "FLOCI_COMPOSE_PROJECT", f"aws-capstone-floci-{os.getpid()}"
    )
    compose_environment = os.environ.copy()
    compose_environment.setdefault("PORTAL_FLOCI_BOOTSTRAP_MODE", "adapters")
    compose_environment.setdefault("FLOCI_DOCKER_NETWORK", f"{project_name}-network")
    cleanup_required = False

    try:
        if managed_container:
            cleanup_required = True
            print(
                f"Starting Floci Compose project {project_name} at {endpoint_url}",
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
                        "60",
                        "--no-deps",
                        "floci",
                    ),
                    cwd=ROOT,
                    env=compose_environment,
                    check=True,
                )
            except FileNotFoundError:
                print(
                    "Docker Compose is required to run the Floci tests.",
                    file=sys.stderr,
                )
                return 1
            except subprocess.CalledProcessError as error:
                print(f"Floci failed to start: {error}", file=sys.stderr)
                return error.returncode

        environment = os.environ.copy()
        environment.pop("AWS_ENDPOINT_URL", None)
        environment.update(
            FLOCI_ENDPOINT_URL=endpoint_url,
            AWS_DEFAULT_REGION="ap-southeast-1",
            AWS_ACCESS_KEY_ID="testing",
            AWS_SECRET_ACCESS_KEY="testing",
        )

        with tempfile.TemporaryDirectory(prefix=".floci-pytest-", dir=ROOT) as path:
            temporary_path = Path(path)
            environment.update(
                TEMP=path,
                TMP=path,
                TMPDIR=path,
            )
            command = [
                sys.executable,
                "-m",
                "pytest",
                "--basetemp",
                str(temporary_path / "base"),
                "-o",
                f"cache_dir={temporary_path / 'cache'}",
                *sys.argv[1:],
            ]
            return subprocess.run(command, cwd=ROOT, env=environment).returncode
    finally:
        if cleanup_required:
            try:
                subprocess.run(
                    compose_command(project_name, "down"),
                    cwd=ROOT,
                    env=compose_environment,
                    check=False,
                )
            except FileNotFoundError:
                pass


if __name__ == "__main__":
    raise SystemExit(main())

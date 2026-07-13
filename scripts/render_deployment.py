#!/usr/bin/env python3
"""Sanitize an ECS task-definition response for CodeDeploy blue/green use."""

from __future__ import annotations

import json
import sys
from pathlib import Path


SERVER_FIELDS = {
    "compatibilities",
    "deregisteredAt",
    "deregisteredBy",
    "registeredAt",
    "registeredBy",
    "requiresAttributes",
    "revision",
    "status",
    "taskDefinitionArn",
}


def render(source: Path, destination: Path) -> None:
    task = json.loads(source.read_text(encoding="utf-8"))
    for field in SERVER_FIELDS:
        task.pop(field, None)
    containers = task.get("containerDefinitions", [])
    web = next((item for item in containers if item.get("name") == "web"), None)
    if web is None:
        raise ValueError("Current task definition has no 'web' container")
    web["image"] = "<IMAGE1_NAME>"
    destination.write_text(
        json.dumps(task, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: render_deployment.py SOURCE DESTINATION")
    render(Path(sys.argv[1]), Path(sys.argv[2]))

#!/usr/bin/env python3
"""Drain project ECS services before stopping Floci's Docker-backed runtime."""

from __future__ import annotations

import argparse
import json
import os
import time
from urllib.parse import urlparse

import boto3


def local_endpoint(value: str) -> str:
    if urlparse(value).hostname not in {"127.0.0.1", "localhost", "floci"}:
        raise RuntimeError("Refusing to drain ECS services on a non-local endpoint")
    return value


def drain(endpoint: str, project: str, timeout: int) -> dict[str, object]:
    client = boto3.client(
        "ecs",
        endpoint_url=local_endpoint(endpoint),
        region_name=os.getenv("AWS_DEFAULT_REGION", "ap-southeast-1"),
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "testing"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "testing"),
    )
    selected: list[tuple[str, str]] = []
    states: dict[tuple[str, str], dict[str, object]] = {}
    for cluster_arn in client.list_clusters()["clusterArns"]:
        service_arns = client.list_services(cluster=cluster_arn)["serviceArns"]
        for service_arn in service_arns:
            service_name = service_arn.rsplit("/", 1)[-1]
            if service_name.startswith(project):
                selected.append((cluster_arn, service_name))
                client.update_service(
                    cluster=cluster_arn,
                    service=service_name,
                    desiredCount=0,
                )
    deadline = time.monotonic() + timeout
    while selected:
        remaining = []
        for cluster, service in selected:
            state = client.describe_services(cluster=cluster, services=[service])[
                "services"
            ][0]
            record = {
                "cluster": cluster,
                "pending_count": state["pendingCount"],
                "running_count": state["runningCount"],
                "service": service,
            }
            states[(cluster, service)] = record
            if state["runningCount"] or state["pendingCount"]:
                remaining.append((cluster, service))
        if not remaining:
            break
        if time.monotonic() >= deadline:
            raise RuntimeError(
                f"Timed out draining Floci ECS services: {list(states.values())}"
            )
        selected = remaining
        time.sleep(0.5)
    return {"drained": list(states.values()), "endpoint": endpoint}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--endpoint",
        default=os.getenv("FLOCI_ENDPOINT_URL", "http://127.0.0.1:4566"),
    )
    parser.add_argument(
        "--project",
        default=os.getenv("PORTAL_FLOCI_PROJECT_NAME", "army-personnel-portal"),
    )
    parser.add_argument("--timeout", type=int, default=90)
    return parser.parse_args()


if __name__ == "__main__":
    arguments = parse_args()
    print(json.dumps(drain(arguments.endpoint, arguments.project, arguments.timeout)))

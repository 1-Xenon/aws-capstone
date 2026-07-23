#!/usr/bin/env python3
"""Start, optionally approve, and wait for the complete local Floci pipeline."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import boto3


TERMINAL_STATES = {"Cancelled", "Failed", "Stopped", "Succeeded", "Superseded"}


def endpoint_url() -> str:
    endpoint = os.getenv("FLOCI_ENDPOINT_URL", "http://127.0.0.1:4566")
    hostname = urlparse(endpoint).hostname
    if hostname not in {"127.0.0.1", "localhost", "floci"}:
        raise RuntimeError(
            "The local pipeline runner refuses non-local AWS endpoints: " + endpoint
        )
    return endpoint


def codepipeline_client():
    return boto3.client(
        "codepipeline",
        endpoint_url=endpoint_url(),
        region_name=os.getenv("AWS_DEFAULT_REGION", "ap-southeast-1"),
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "testing"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "testing"),
    )


def action_states(client, pipeline_name: str) -> list[dict[str, object]]:
    response = client.get_pipeline_state(name=pipeline_name)
    return [
        {
            "action": action["actionName"],
            "execution": action.get("latestExecution", {}),
            "stage": stage["stageName"],
        }
        for stage in response["stageStates"]
        for action in stage["actionStates"]
    ]


def execution_status(client, pipeline_name: str, execution_id: str) -> str:
    executions = client.list_pipeline_executions(
        pipelineName=pipeline_name,
        maxResults=100,
    )["pipelineExecutionSummaries"]
    execution = next(
        (item for item in executions if item["pipelineExecutionId"] == execution_id),
        None,
    )
    if execution is None:
        raise RuntimeError(f"Pipeline execution {execution_id} was not found")
    return str(execution["status"])


def run_pipeline(
    pipeline_name: str,
    approve: bool,
    timeout_seconds: int,
    approval_summary: str,
) -> dict[str, object]:
    client = codepipeline_client()
    execution_id = client.start_pipeline_execution(name=pipeline_name)[
        "pipelineExecutionId"
    ]
    deadline = time.monotonic() + timeout_seconds
    approved = False
    last_status = None
    while True:
        status = execution_status(client, pipeline_name, execution_id)
        if status != last_status:
            print(f"{execution_id}: {status}", file=sys.stderr, flush=True)
            last_status = status
        states = action_states(client, pipeline_name)
        manual = next(
            (
                item
                for item in states
                if item["stage"] == "Approval"
                and item["action"] == "AdministratorApproval"
                and item["execution"].get("status") == "InProgress"
                and item["execution"].get("token")
            ),
            None,
        )
        if manual and approve and not approved:
            client.put_approval_result(
                pipelineName=pipeline_name,
                stageName="Approval",
                actionName="AdministratorApproval",
                result={"status": "Approved", "summary": approval_summary},
                token=manual["execution"]["token"],
            )
            approved = True
            print("Approved local AdministratorApproval action.", file=sys.stderr)
        elif manual and not approve:
            print(
                "Manual approval is waiting; approve it in Floci or rerun with "
                "--approve.",
                file=sys.stderr,
            )
        if status in TERMINAL_STATES:
            result = {
                "actions": [
                    {
                        "action": item["action"],
                        "stage": item["stage"],
                        "status": item["execution"].get("status"),
                        "summary": item["execution"].get("summary"),
                    }
                    for item in states
                ],
                "approved_by_runner": approved,
                "execution_id": execution_id,
                "pipeline": pipeline_name,
                "status": status,
            }
            if status != "Succeeded":
                raise RuntimeError(json.dumps(result, indent=2))
            return result
        if time.monotonic() >= deadline:
            raise RuntimeError(
                f"Pipeline execution {execution_id} did not finish within "
                f"{timeout_seconds} seconds"
            )
        time.sleep(1)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--pipeline",
        default=os.getenv("PORTAL_FLOCI_PIPELINE", "army-personnel-portal-production"),
    )
    parser.add_argument(
        "--approve",
        action="store_true",
        help="approve the local manual gate after its notification action succeeds",
    )
    parser.add_argument(
        "--approval-summary",
        default="Automated local verification; never a production approval",
    )
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--output", type=Path)
    return parser.parse_args()


if __name__ == "__main__":
    arguments = parse_args()
    result = run_pipeline(
        arguments.pipeline,
        arguments.approve,
        arguments.timeout,
        arguments.approval_summary,
    )
    rendered = json.dumps(result, indent=2) + "\n"
    if arguments.output:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")

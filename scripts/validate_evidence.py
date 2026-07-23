#!/usr/bin/env python3
"""Validate correlated AWS evidence without making AWS API calls."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any


EXPECTED_ACTIONS = (
    ("Source", "GitHub"),
    ("Build", "TestPackagePublish"),
    ("SecurityScan", "BanditAndSafety"),
    ("IntegrationTest", "MockedAwsAndBdd"),
    ("Approval", "AdministratorApproval"),
    ("Deploy", "EcsBlueGreen"),
    ("Verify", "HealthAndAlarms"),
)
EXPECTED_STAGES = tuple(stage for stage, _ in EXPECTED_ACTIONS)


def read_json(path: str | Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def validate_pipeline_state(payload: dict[str, Any]) -> str:
    states = payload.get("stageStates") or []
    if tuple(item.get("stageName") for item in states) != EXPECTED_STAGES:
        raise ValueError("pipeline does not contain the seven required stages in order")

    execution_ids = set()
    for item in states:
        latest = item.get("latestExecution") or {}
        if latest.get("status") != "Succeeded":
            raise ValueError(f"pipeline stage did not succeed: {item.get('stageName')}")
        execution_ids.add(latest.get("pipelineExecutionId"))
    if len(execution_ids) != 1 or None in execution_ids:
        raise ValueError("seven stage states do not belong to one pipeline execution")
    return execution_ids.pop()


def _successful_action(
    attempts: list[dict[str, Any]], key: tuple[str, str]
) -> dict[str, Any]:
    succeeded = [item for item in attempts if item.get("status") == "Succeeded"]
    if not succeeded:
        raise ValueError(f"pipeline action did not succeed: {key}")
    return max(succeeded, key=lambda item: str(item.get("lastUpdateTime", "")))


def validate_action_executions(payload: dict[str, Any]) -> tuple[str, str]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for item in payload.get("actionExecutionDetails") or []:
        grouped[(item.get("stageName"), item.get("actionName"))].append(item)
    if set(grouped) != set(EXPECTED_ACTIONS):
        missing = set(EXPECTED_ACTIONS) - set(grouped)
        extra = set(grouped) - set(EXPECTED_ACTIONS)
        raise ValueError(f"unexpected action set; missing={missing}, extra={extra}")

    rows = ["STAGE | ACTION | STATUS | EXTERNAL EXECUTION"]
    selected = {}
    for key in EXPECTED_ACTIONS:
        item = _successful_action(grouped[key], key)
        selected[key] = item
        external = ((item.get("output") or {}).get("executionResult") or {}).get(
            "externalExecutionId", "-"
        )
        rows.append(f"{key[0]} | {key[1]} | Succeeded | {external}")

    deploy = selected[("Deploy", "EcsBlueGreen")]
    deployment_id = ((deploy.get("output") or {}).get("executionResult") or {}).get(
        "externalExecutionId"
    )
    if not deployment_id or not deployment_id.startswith("d-"):
        raise ValueError("deploy action did not expose a CodeDeploy deployment ID")
    return deployment_id, "\n".join(rows) + "\n"


def validate_pipeline_audit(
    payload: dict[str, Any], pipeline: str, execution_id: str
) -> str:
    matched = {}
    for event in payload.get("events") or []:
        try:
            message = json.loads(event.get("message", ""))
        except json.JSONDecodeError:
            continue
        detail = message.get("detail") or {}
        if (
            message.get("detail-type") == "CodePipeline Action Execution State Change"
            and detail.get("pipeline") == pipeline
            and detail.get("execution-id") == execution_id
            and detail.get("state") == "SUCCEEDED"
        ):
            matched[(detail.get("stage"), detail.get("action"))] = message.get("time")
    missing = set(EXPECTED_ACTIONS) - set(matched)
    if missing:
        raise ValueError(f"CloudWatch audit log lacks successful events: {missing}")
    rows = ["TIME | STAGE | ACTION | STATE"]
    for stage, action in EXPECTED_ACTIONS:
        rows.append(f"{matched[(stage, action)]} | {stage} | {action} | SUCCEEDED")
    return "\n".join(rows) + "\n"


def validate_subscription(payload: dict[str, Any], expected_email: str) -> str:
    matched = [
        item
        for item in payload.get("Subscriptions") or []
        if item.get("Protocol") == "email"
        and item.get("Endpoint") == expected_email
        and item.get("SubscriptionArn") != "PendingConfirmation"
    ]
    if len(matched) != 1:
        raise ValueError(
            f"confirmed approval subscription not found for {expected_email}"
        )
    item = matched[0]
    return (
        "ENDPOINT | PROTOCOL | SUBSCRIPTION ARN\n"
        f"{item['Endpoint']} | {item['Protocol']} | {item['SubscriptionArn']}\n"
    )


def validate_approval_events(payload: dict[str, Any], pipeline: str) -> str:
    matched = []
    for event in payload.get("Events") or []:
        try:
            detail = json.loads(event.get("CloudTrailEvent", ""))
        except json.JSONDecodeError:
            continue
        request = detail.get("requestParameters") or {}
        result = request.get("result") or {}
        if (
            detail.get("eventName") == "PutApprovalResult"
            and request.get("pipelineName") == pipeline
            and request.get("stageName") == "Approval"
            and request.get("actionName") == "AdministratorApproval"
            and result.get("status") == "Approved"
        ):
            matched.append(
                (event["EventTime"], event.get("Username", "unknown"), event["EventId"])
            )
    if not matched:
        raise ValueError(
            f"no exact Approved AdministratorApproval event found for {pipeline}"
        )
    rows = ["EVENT TIME | APPROVER | EVENT ID"]
    rows.extend(" | ".join(row) for row in matched)
    return "\n".join(rows) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    state = subparsers.add_parser("pipeline-state")
    state.add_argument("source")
    actions = subparsers.add_parser("pipeline-actions")
    actions.add_argument("source")
    actions.add_argument("summary")
    audit = subparsers.add_parser("pipeline-audit")
    audit.add_argument("source")
    audit.add_argument("pipeline")
    audit.add_argument("execution_id")
    subscription = subparsers.add_parser("subscription")
    subscription.add_argument("source")
    subscription.add_argument("email")
    approval = subparsers.add_parser("approval")
    approval.add_argument("source")
    approval.add_argument("pipeline")
    args = parser.parse_args()

    payload = read_json(args.source)
    if args.command == "pipeline-state":
        print(validate_pipeline_state(payload))
    elif args.command == "pipeline-actions":
        deployment_id, summary = validate_action_executions(payload)
        Path(args.summary).write_text(summary, encoding="utf-8")
        print(deployment_id)
    elif args.command == "pipeline-audit":
        print(
            validate_pipeline_audit(payload, args.pipeline, args.execution_id), end=""
        )
    elif args.command == "subscription":
        print(validate_subscription(payload, args.email), end="")
    elif args.command == "approval":
        print(validate_approval_events(payload, args.pipeline), end="")


if __name__ == "__main__":
    main()

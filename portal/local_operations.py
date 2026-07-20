"""Local-only notification capture and operations dashboard for Floci."""

from __future__ import annotations

import os
from collections import defaultdict, deque
from datetime import datetime, timezone
from functools import lru_cache
from threading import Lock

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from flask import Flask, abort, jsonify, request


app = Flask(__name__)
_records: dict[str, deque] = defaultdict(lambda: deque(maxlen=100))
_records_lock = Lock()
_allowed_channels = {"alarms", "approvals", "audit"}


@lru_cache(maxsize=16)
def _aws_client(service_name: str):
    return boto3.client(
        service_name,
        region_name=os.getenv("AWS_REGION", "ap-southeast-1"),
        endpoint_url=os.getenv("AWS_ENDPOINT_URL", "http://floci:4566"),
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "testing"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "testing"),
    )


def _record(channel: str, payload: dict) -> None:
    entry = {
        "channel": channel,
        "payload": payload,
        "received_at": datetime.now(timezone.utc).isoformat(),
    }
    with _records_lock:
        _records[channel].appendleft(entry)


@app.get("/health")
def health():
    return jsonify({"service": "floci-local-operations", "status": "healthy"})


@app.post("/sns/<channel>")
def receive_sns(channel: str):
    if channel not in _allowed_channels:
        abort(404)
    payload = request.get_json(force=True)
    if payload.get("Type") == "SubscriptionConfirmation":
        _aws_client("sns").confirm_subscription(
            TopicArn=payload["TopicArn"],
            Token=payload["Token"],
        )
        return jsonify({"confirmed": True, "topic": payload["TopicArn"]})
    _record(channel, payload)
    return jsonify({"captured": True}), 202


@app.get("/notifications/<channel>")
def notifications(channel: str):
    if channel not in _allowed_channels:
        abort(404)
    with _records_lock:
        records = list(_records[channel])
    return jsonify({"channel": channel, "records": records})


@app.delete("/notifications")
def clear_notifications():
    with _records_lock:
        _records.clear()
    return "", 204


def _stage_state() -> list[dict[str, str | None]]:
    pipeline_name = os.getenv(
        "PORTAL_FLOCI_PIPELINE", "army-personnel-portal-production"
    )
    state = _aws_client("codepipeline").get_pipeline_state(name=pipeline_name)
    return [
        {
            "action": action["actionName"],
            "stage": stage["stageName"],
            "status": action.get("latestExecution", {}).get("status"),
        }
        for stage in state["stageStates"]
        for action in stage["actionStates"]
    ]


@app.get("/dashboard")
def dashboard():
    try:
        cloudwatch = _aws_client("cloudwatch")
        metrics = cloudwatch.list_metrics(Namespace="ArmyPersonnelPortal").get(
            "Metrics", []
        )
        alarms = cloudwatch.describe_alarms(AlarmNamePrefix="army-personnel-portal-")[
            "MetricAlarms"
        ]
        log_groups = _aws_client("logs").describe_log_groups(logGroupNamePrefix="/")[
            "logGroups"
        ]
        trail_name = os.getenv(
            "PORTAL_FLOCI_TRAIL", "army-personnel-portal-local-audit"
        )
        trail = _aws_client("cloudtrail").get_trail_status(Name=trail_name)
    except (BotoCoreError, ClientError, KeyError) as error:
        return jsonify({"error": str(error), "status": "unavailable"}), 503

    with _records_lock:
        notification_counts = {
            channel: len(_records[channel]) for channel in sorted(_allowed_channels)
        }
    return jsonify(
        {
            "alarms": [
                {"name": item["AlarmName"], "state": item["StateValue"]}
                for item in alarms
            ],
            "cloudtrail": {
                "is_logging": trail["IsLogging"],
                "records_live_api_calls": False,
            },
            "log_groups": [item["logGroupName"] for item in log_groups],
            "metrics": sorted(
                {f"{item['Namespace']}/{item['MetricName']}" for item in metrics}
            ),
            "notifications": notification_counts,
            "pipeline": _stage_state(),
        }
    )

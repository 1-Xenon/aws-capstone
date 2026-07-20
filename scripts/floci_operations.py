#!/usr/bin/env python3
"""Exercise local scaling, notification, monitoring, and audit substitutes."""

from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import boto3


def aws_client(service_name: str):
    return boto3.client(
        service_name,
        region_name=os.getenv("AWS_REGION", "ap-southeast-1"),
        endpoint_url=os.environ["AWS_ENDPOINT_URL"],
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "testing"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "testing"),
    )


def required_environment(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"{name} is required")
    return value


def pipeline_stage_states() -> list[dict[str, str | None]]:
    pipeline = aws_client("codepipeline").get_pipeline_state(
        name=required_environment("CODEPIPELINE_NAME")
    )
    return [
        {
            "action": action["actionName"],
            "stage": stage["stageName"],
            "status": action.get("latestExecution", {}).get("status"),
        }
        for stage in pipeline["stageStates"]
        for action in stage["actionStates"]
    ]


def put_pipeline_event(detail_type: str, detail: dict[str, Any]) -> str:
    response = aws_client("events").put_events(
        Entries=[
            {
                "Source": "local.codepipeline",
                "DetailType": detail_type,
                "Detail": json.dumps(detail, separators=(",", ":")),
                "EventBusName": "default",
            }
        ]
    )["Entries"][0]
    if response.get("ErrorCode"):
        raise RuntimeError(f"EventBridge rejected local audit event: {response}")
    return response["EventId"]


def notify_approval() -> dict[str, Any]:
    pipeline_name = required_environment("CODEPIPELINE_NAME")
    states = pipeline_stage_states()
    message = {
        "pipeline": pipeline_name,
        "required_action": "manual-approval",
        "stages": states,
    }
    message_id = aws_client("sns").publish(
        TopicArn=required_environment("APPROVAL_TOPIC_ARN"),
        Subject=f"Local approval required: {pipeline_name}",
        Message=json.dumps(message, sort_keys=True),
    )["MessageId"]
    event_id = put_pipeline_event("Pipeline Approval Requested", message)
    return {"event_id": event_id, "message_id": message_id, **message}


def wait_for_service_count(
    ecs, cluster: str, service: str, desired_count: int
) -> dict[str, Any]:
    deadline = time.monotonic() + 90
    while True:
        description = ecs.describe_services(cluster=cluster, services=[service])[
            "services"
        ][0]
        if (
            description["desiredCount"] == desired_count
            and description["runningCount"] == desired_count
            and description["pendingCount"] == 0
        ):
            return description
        if time.monotonic() >= deadline:
            raise RuntimeError(
                f"Scaling probe did not reach {desired_count} running tasks: "
                f"{description.get('events', [])[:3]}"
            )
        time.sleep(0.5)


def exercise_scaling() -> dict[str, Any]:
    cluster = required_environment("ECS_CLUSTER")
    service = required_environment("SCALING_PROBE_SERVICE")
    alarm_name = required_environment("SCALING_ALARM_NAME")
    alarm_topic_arn = required_environment("ALARM_TOPIC_ARN")
    dimensions = [
        {"Name": "ClusterName", "Value": cluster},
        {"Name": "ServiceName", "Value": service},
    ]
    cloudwatch = aws_client("cloudwatch")
    ecs = aws_client("ecs")
    cloudwatch.put_metric_data(
        Namespace="AWS/ECS",
        MetricData=[
            {
                "MetricName": "CPUUtilization",
                "Dimensions": dimensions,
                "Unit": "Percent",
                "Value": 90,
            }
        ],
    )
    cloudwatch.set_alarm_state(
        AlarmName=alarm_name,
        StateValue="ALARM",
        StateReason="Deterministic high-CPU input for the Floci scaling substitute",
    )
    ecs.update_service(cluster=cluster, service=service, desiredCount=2)
    scaled_out = wait_for_service_count(ecs, cluster, service, 2)
    alarm_message_id = aws_client("sns").publish(
        TopicArn=alarm_topic_arn,
        Subject=f"ALARM: {alarm_name}",
        Message=json.dumps({"alarm": alarm_name, "desired_count": 2, "state": "ALARM"}),
    )["MessageId"]

    cloudwatch.put_metric_data(
        Namespace="AWS/ECS",
        MetricData=[
            {
                "MetricName": "CPUUtilization",
                "Dimensions": dimensions,
                "Unit": "Percent",
                "Value": 10,
            }
        ],
    )
    cloudwatch.set_alarm_state(
        AlarmName=alarm_name,
        StateValue="OK",
        StateReason="Deterministic recovery input for the Floci scaling substitute",
    )
    ecs.update_service(cluster=cluster, service=service, desiredCount=1)
    scaled_in = wait_for_service_count(ecs, cluster, service, 1)
    recovery_message_id = aws_client("sns").publish(
        TopicArn=alarm_topic_arn,
        Subject=f"OK: {alarm_name}",
        Message=json.dumps({"alarm": alarm_name, "desired_count": 1, "state": "OK"}),
    )["MessageId"]
    return {
        "alarm": alarm_name,
        "alarm_message_id": alarm_message_id,
        "final_alarm_state": cloudwatch.describe_alarms(AlarmNames=[alarm_name])[
            "MetricAlarms"
        ][0]["StateValue"],
        "recovery_message_id": recovery_message_id,
        "scaled_in_running_count": scaled_in["runningCount"],
        "scaled_out_running_count": scaled_out["runningCount"],
    }


def exercise_metrics_and_logs() -> dict[str, Any]:
    cloudwatch = aws_client("cloudwatch")
    dimensions = [{"Name": "Environment", "Value": "local"}]
    cloudwatch.put_metric_data(
        Namespace="ArmyPersonnelPortal",
        MetricData=[
            {
                "MetricName": "Latency",
                "Dimensions": dimensions,
                "Unit": "Milliseconds",
                "Value": 125,
            },
            {
                "MetricName": "ErrorCount",
                "Dimensions": dimensions,
                "Unit": "Count",
                "Value": 0,
            },
        ],
    )
    now = datetime.now(timezone.utc)
    statistics = cloudwatch.get_metric_statistics(
        Namespace="ArmyPersonnelPortal",
        MetricName="Latency",
        Dimensions=dimensions,
        StartTime=now - timedelta(minutes=5),
        EndTime=now + timedelta(minutes=1),
        Period=60,
        Statistics=["Average"],
    )["Datapoints"]
    if not statistics:
        raise RuntimeError("Floci did not return the published Latency metric")

    logs = aws_client("logs")
    group = "/aws/local/army-personnel-portal/operations"
    stream = f"verification-{int(now.timestamp())}"
    groups = logs.describe_log_groups(logGroupNamePrefix=group)["logGroups"]
    if not any(item["logGroupName"] == group for item in groups):
        logs.create_log_group(logGroupName=group)
        logs.put_retention_policy(logGroupName=group, retentionInDays=30)
    logs.create_log_stream(logGroupName=group, logStreamName=stream)
    marker = f"local-observability-passed-{int(now.timestamp())}"
    logs.put_log_events(
        logGroupName=group,
        logStreamName=stream,
        logEvents=[{"timestamp": int(now.timestamp() * 1000), "message": marker}],
    )
    events = logs.filter_log_events(logGroupName=group, filterPattern=marker)["events"]
    if not any(marker in item["message"] for item in events):
        raise RuntimeError("Floci did not return the published operations log event")
    return {
        "latency_datapoints": len(statistics),
        "log_group": group,
        "log_marker": marker,
        "log_matches": len(events),
    }


def cloudtrail_boundary() -> dict[str, Any]:
    trail_name = required_environment("CLOUDTRAIL_NAME")
    cloudtrail = aws_client("cloudtrail")
    status = cloudtrail.get_trail_status(Name=trail_name)
    lookup_events = cloudtrail.lookup_events(MaxResults=50)["Events"]
    native_objects = (
        aws_client("s3")
        .list_objects_v2(Bucket=required_environment("AUDIT_BUCKET"), Prefix="AWSLogs/")
        .get("Contents", [])
    )
    return {
        "is_logging": status["IsLogging"],
        "live_api_events_recorded": len(lookup_events),
        "native_trail_objects": len(native_objects),
        "substitute": "local S3 operational evidence",
    }


def exercise(output_path: Path) -> dict[str, Any]:
    result = {
        "cloudtrail": cloudtrail_boundary(),
        "metrics_and_logs": exercise_metrics_and_logs(),
        "pipeline": pipeline_stage_states(),
        "scaling": exercise_scaling(),
        "status": "passed",
    }
    result["pipeline_event_id"] = put_pipeline_event(
        "Pipeline Operational Verification", result
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps(result, indent=2, sort_keys=True) + "\n"
    output_path.write_text(body, encoding="utf-8")
    key = (
        "local-audit/"
        f"{required_environment('CODEPIPELINE_NAME')}-"
        f"{int(time.time())}.json"
    )
    aws_client("s3").put_object(
        Bucket=required_environment("AUDIT_BUCKET"),
        Key=key,
        Body=body.encode("utf-8"),
        ContentType="application/json",
        Metadata={"cloudtrail-substitute": "true"},
    )
    result["audit_evidence_key"] = key
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("notify-approval")
    exercise_parser = subparsers.add_parser("exercise")
    exercise_parser.add_argument(
        "--output",
        type=Path,
        default=Path("evidence/live/post-deploy/floci-operations.json"),
    )
    return parser.parse_args()


if __name__ == "__main__":
    arguments = parse_args()
    result = (
        notify_approval()
        if arguments.command == "notify-approval"
        else exercise(arguments.output)
    )
    print(json.dumps(result, indent=2, sort_keys=True))

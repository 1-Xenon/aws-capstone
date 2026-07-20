from __future__ import annotations

import json
import os
import time
import uuid
from datetime import datetime, timedelta, timezone
from urllib.request import urlopen

import boto3
import pytest


pytestmark = [pytest.mark.integration, pytest.mark.floci]


@pytest.fixture(scope="module")
def local_operations():
    endpoint_url = os.getenv("FLOCI_ENDPOINT_URL")
    operations_url = os.getenv("FLOCI_OPERATIONS_URL")
    if not endpoint_url or not operations_url:
        pytest.skip(
            "set FLOCI_ENDPOINT_URL and FLOCI_OPERATIONS_URL to run operations tests"
        )
    clients = {
        name: boto3.client(
            name,
            endpoint_url=endpoint_url,
            region_name="ap-southeast-1",
            aws_access_key_id="testing",
            aws_secret_access_key="testing",
        )
        for name in ("cloudwatch", "ecs", "events", "logs", "sns")
    }
    return {"clients": clients, "url": operations_url.rstrip("/")}


def read_json(url: str):
    with urlopen(url, timeout=10) as response:  # nosec B310
        return json.loads(response.read().decode("utf-8"))


def wait_for_message(base_url: str, channel: str, marker: str) -> dict:
    deadline = time.monotonic() + 15
    while True:
        records = read_json(f"{base_url}/notifications/{channel}")["records"]
        match = next(
            (
                record
                for record in records
                if marker in record["payload"].get("Message", "")
            ),
            None,
        )
        if match:
            return match
        if time.monotonic() >= deadline:
            pytest.fail(f"{marker} was not captured on {channel}")
        time.sleep(0.25)


def test_dashboard_exposes_local_operational_boundaries(local_operations):
    dashboard = read_json(f"{local_operations['url']}/dashboard")
    assert dashboard["cloudtrail"] == {
        "is_logging": True,
        "records_live_api_calls": False,
    }
    assert any(item["stage"] == "Approval" for item in dashboard["pipeline"])
    assert "/ecs/army-personnel-portal-local-runtime" in dashboard["log_groups"]


def test_sns_http_capture_and_eventbridge_audit_delivery(local_operations):
    clients = local_operations["clients"]
    topics = clients["sns"].list_topics()["Topics"]
    approval_topic = next(
        item["TopicArn"]
        for item in topics
        if item["TopicArn"].endswith(":army-personnel-portal-local-approvals")
    )
    marker = f"approval-{uuid.uuid4().hex}"
    clients["sns"].publish(TopicArn=approval_topic, Message=marker)
    assert (
        wait_for_message(local_operations["url"], "approvals", marker)["payload"][
            "TopicArn"
        ]
        == approval_topic
    )

    audit_marker = f"audit-{uuid.uuid4().hex}"
    response = clients["events"].put_events(
        Entries=[
            {
                "Source": "local.codepipeline",
                "DetailType": "Integration Test",
                "Detail": json.dumps({"marker": audit_marker}),
                "EventBusName": "default",
            }
        ]
    )
    assert response["FailedEntryCount"] == 0
    assert (
        audit_marker
        in wait_for_message(local_operations["url"], "audit", audit_marker)["payload"][
            "Message"
        ]
    )


def test_cloudwatch_metric_alarm_and_log_round_trip(local_operations):
    clients = local_operations["clients"]
    cloudwatch = clients["cloudwatch"]
    marker = uuid.uuid4().hex
    metric_name = f"IntegrationProbe{marker}"
    cloudwatch.put_metric_data(
        Namespace="ArmyPersonnelPortal",
        MetricData=[{"MetricName": metric_name, "Value": 7, "Unit": "Count"}],
    )
    now = datetime.now(timezone.utc)
    points = cloudwatch.get_metric_statistics(
        Namespace="ArmyPersonnelPortal",
        MetricName=metric_name,
        StartTime=now - timedelta(minutes=2),
        EndTime=now + timedelta(minutes=1),
        Period=60,
        Statistics=["Sum"],
    )["Datapoints"]
    assert points and points[0]["Sum"] == 7

    alarm_name = f"army-personnel-portal-local-integration-{marker}"
    cloudwatch.put_metric_alarm(
        AlarmName=alarm_name,
        Namespace="ArmyPersonnelPortal",
        MetricName=metric_name,
        Statistic="Sum",
        Period=60,
        EvaluationPeriods=1,
        Threshold=5,
        ComparisonOperator="GreaterThanThreshold",
    )
    try:
        cloudwatch.set_alarm_state(
            AlarmName=alarm_name,
            StateValue="ALARM",
            StateReason="integration test",
        )
        assert (
            cloudwatch.describe_alarms(AlarmNames=[alarm_name])["MetricAlarms"][0][
                "StateValue"
            ]
            == "ALARM"
        )
    finally:
        cloudwatch.delete_alarms(AlarmNames=[alarm_name])

    logs = clients["logs"]
    group = f"/aws/local/integration/{marker}"
    stream = "test"
    logs.create_log_group(logGroupName=group)
    try:
        logs.create_log_stream(logGroupName=group, logStreamName=stream)
        logs.put_log_events(
            logGroupName=group,
            logStreamName=stream,
            logEvents=[{"timestamp": int(now.timestamp() * 1000), "message": marker}],
        )
        events = logs.filter_log_events(logGroupName=group, filterPattern=marker)[
            "events"
        ]
        assert [item["message"] for item in events] == [marker]
    finally:
        logs.delete_log_group(logGroupName=group)


def test_scaling_substitute_runs_two_real_tasks_then_recovers(local_operations):
    ecs = local_operations["clients"]["ecs"]
    cluster = "army-personnel-portal-production"
    service = "army-personnel-portal-local-scaling-probe"

    def wait_for(desired: int):
        deadline = time.monotonic() + 60
        while True:
            state = ecs.describe_services(cluster=cluster, services=[service])[
                "services"
            ][0]
            if state["runningCount"] == desired and state["pendingCount"] == 0:
                return state
            if time.monotonic() >= deadline:
                pytest.fail(f"scaling probe did not reach {desired}: {state}")
            time.sleep(0.5)

    try:
        ecs.update_service(cluster=cluster, service=service, desiredCount=2)
        assert wait_for(2)["runningCount"] == 2
    finally:
        ecs.update_service(cluster=cluster, service=service, desiredCount=1)
        wait_for(1)

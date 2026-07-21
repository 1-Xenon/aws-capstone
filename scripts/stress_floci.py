#!/usr/bin/env python3
"""Load the local portal and demonstrate its Floci alarm paths."""

from __future__ import annotations

import argparse
import json
import math
import os
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import urlopen

import boto3


ALARM_SUFFIXES = {
    "cpu": "-high-cpu",
    "errors": "-errors",
    "latency": "-latency",
}
NORMAL_VALUES = {"cpu": 10.0, "errors": 0.0, "latency": 100.0}
UNITS = {"cpu": "Percent", "errors": "Count", "latency": "Milliseconds"}


def require_local_url(url: str, label: str) -> str:
    hostname = urlparse(url).hostname or ""
    if hostname not in {"127.0.0.1", "localhost"} and not hostname.endswith(
        ".localhost"
    ):
        raise RuntimeError(f"Refusing non-local {label}: {url}")
    return url.rstrip("/")


def endpoint_url() -> str:
    return require_local_url(
        os.getenv(
            "FLOCI_ENDPOINT_URL",
            os.getenv("AWS_ENDPOINT_URL", "http://127.0.0.1:4566"),
        ),
        "AWS endpoint",
    )


def aws_client(service_name: str):
    return boto3.client(
        service_name,
        endpoint_url=endpoint_url(),
        region_name=os.getenv("AWS_REGION", "ap-southeast-1"),
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "testing"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "testing"),
    )


def request_once(url: str, timeout: float) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        with urlopen(url, timeout=timeout) as response:  # nosec B310
            response.read()
            status = response.status
            error = None
    except HTTPError as exc:
        status = exc.code
        error = str(exc)
    except (TimeoutError, URLError, OSError) as exc:
        status = 0
        error = str(exc)
    return {
        "error": error,
        "latency_ms": (time.perf_counter() - started) * 1000,
        "status": status,
    }


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    index = max(0, math.ceil(len(ordered) * fraction) - 1)
    return ordered[index]


def generate_load(
    url: str,
    requests: int,
    concurrency: int,
    timeout: float,
) -> dict[str, Any]:
    if requests < 1:
        raise ValueError("requests must be positive")
    if concurrency < 1 or concurrency > 512:
        raise ValueError("concurrency must be between 1 and 512")
    target = require_local_url(url, "stress target")
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=min(concurrency, requests)) as executor:
        results = list(
            executor.map(
                lambda _: request_once(target, timeout),
                range(requests),
            )
        )
    duration = time.perf_counter() - started
    latencies = [item["latency_ms"] for item in results]
    statuses = Counter(str(item["status"]) for item in results)
    return {
        "client_failures": statuses.get("0", 0),
        "concurrency": concurrency,
        "duration_seconds": round(duration, 3),
        "http_4xx": sum(
            count for code, count in statuses.items() if code.startswith("4")
        ),
        "http_5xx": sum(
            count for code, count in statuses.items() if code.startswith("5")
        ),
        "latency_ms": {
            "average": round(sum(latencies) / len(latencies), 3),
            "p50": round(percentile(latencies, 0.50), 3),
            "p95": round(percentile(latencies, 0.95), 3),
            "p99": round(percentile(latencies, 0.99), 3),
        },
        "requests": requests,
        "requests_per_second": round(requests / duration, 3),
        "statuses": dict(sorted(statuses.items())),
        "target": target,
    }


def selected_alarm_types(selection: str) -> list[str]:
    return list(ALARM_SUFFIXES) if selection == "all" else [selection]


def get_alarm(cloudwatch, prefix: str, alarm_type: str) -> dict[str, Any]:
    name = prefix + ALARM_SUFFIXES[alarm_type]
    alarms = cloudwatch.describe_alarms(AlarmNames=[name])["MetricAlarms"]
    if not alarms:
        raise RuntimeError(f"Floci alarm was not found: {name}")
    return alarms[0]


def breach_value(alarm_type: str, alarm: dict[str, Any], load: dict[str, Any]) -> float:
    threshold = float(alarm["Threshold"])
    if alarm_type == "errors":
        return max(float(load["http_5xx"]), threshold)
    if alarm_type == "latency":
        return max(float(load["latency_ms"]["p95"]), threshold + 250)
    return max(90.0, threshold + 15)


def find_alarm_topic(sns, project: str) -> str:
    suffix = f":{project}-local-alarms"
    topics = sns.list_topics()["Topics"]
    matches = [item["TopicArn"] for item in topics if item["TopicArn"].endswith(suffix)]
    if len(matches) != 1:
        raise RuntimeError(
            f"Expected one local alarm topic ending {suffix}, found {len(matches)}"
        )
    return matches[0]


def set_alarm(
    cloudwatch,
    sns,
    topic_arn: str,
    alarm_type: str,
    alarm: dict[str, Any],
    value: float,
    state: str,
    load: dict[str, Any] | None,
) -> dict[str, Any]:
    cloudwatch.put_metric_data(
        Namespace=alarm["Namespace"],
        MetricData=[
            {
                "MetricName": alarm["MetricName"],
                "Dimensions": alarm.get("Dimensions", []),
                "Unit": UNITS[alarm_type],
                "Value": value,
            }
        ],
    )
    reason = (
        "Explicit local Floci stress bridge; Floci 1.5.33 does not evaluate "
        f"metric alarms automatically. value={value}"
    )
    cloudwatch.set_alarm_state(
        AlarmName=alarm["AlarmName"],
        StateValue=state,
        StateReason=reason,
    )
    message = {
        "alarm": alarm["AlarmName"],
        "load": load,
        "metric": alarm["MetricName"],
        "state": state,
        "value": value,
    }
    message_id = sns.publish(
        TopicArn=topic_arn,
        Subject=f"{state}: {alarm['AlarmName']}",
        Message=json.dumps(message, sort_keys=True),
    )["MessageId"]
    return {**message, "message_id": message_id}


def run_stress(arguments: argparse.Namespace) -> dict[str, Any]:
    load = generate_load(
        arguments.url,
        arguments.requests,
        arguments.concurrency,
        arguments.timeout,
    )
    cloudwatch = aws_client("cloudwatch")
    sns = aws_client("sns")
    topic_arn = find_alarm_topic(sns, arguments.project)
    alarms = []
    for alarm_type in selected_alarm_types(arguments.alarm):
        alarm = get_alarm(cloudwatch, arguments.alarm_prefix, alarm_type)
        alarms.append(
            set_alarm(
                cloudwatch,
                sns,
                topic_arn,
                alarm_type,
                alarm,
                breach_value(alarm_type, alarm, load),
                "ALARM",
                load,
            )
        )
    return {
        "alarms": alarms,
        "dashboard": "http://127.0.0.1:8082/dashboard",
        "load": load,
        "recovery_command": (
            f"python scripts/stress_floci.py recover --alarm {arguments.alarm}"
        ),
        "status": "alarm-triggered",
    }


def recover(arguments: argparse.Namespace) -> dict[str, Any]:
    cloudwatch = aws_client("cloudwatch")
    sns = aws_client("sns")
    topic_arn = find_alarm_topic(sns, arguments.project)
    alarms = []
    for alarm_type in selected_alarm_types(arguments.alarm):
        alarm = get_alarm(cloudwatch, arguments.alarm_prefix, alarm_type)
        alarms.append(
            set_alarm(
                cloudwatch,
                sns,
                topic_arn,
                alarm_type,
                alarm,
                NORMAL_VALUES[alarm_type],
                "OK",
                None,
            )
        )
    return {
        "alarms": alarms,
        "dashboard": "http://127.0.0.1:8082/dashboard",
        "status": "recovered",
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Load the real local portal path, publish the measured/fault-injected "
            "metric, and bridge Floci alarms into ALARM or OK."
        )
    )
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--alarm", choices=["cpu", "errors", "latency", "all"], default="cpu"
    )
    common.add_argument("--project", default="army-personnel-portal")
    common.add_argument("--alarm-prefix", default="army-personnel-portal-production")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", parents=[common])
    run.add_argument("--url", default="http://127.0.0.1:8081/local-auth/health")
    run.add_argument("--requests", type=int, default=500)
    run.add_argument("--concurrency", type=int, default=64)
    run.add_argument("--timeout", type=float, default=10)
    commands.add_parser("recover", parents=[common])
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    result = run_stress(args) if args.command == "run" else recover(args)
    print(json.dumps(result, indent=2, sort_keys=True))

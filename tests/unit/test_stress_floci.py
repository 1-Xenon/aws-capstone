from unittest.mock import Mock

import pytest

from scripts import stress_floci


def test_non_local_urls_are_rejected():
    with pytest.raises(RuntimeError, match="Refusing non-local"):
        stress_floci.require_local_url("https://example.com/health", "target")


def test_percentile_uses_nearest_rank():
    assert stress_floci.percentile([40, 10, 30, 20], 0.50) == 20
    assert stress_floci.percentile([40, 10, 30, 20], 0.95) == 40


def test_breach_values_cross_configured_thresholds():
    load = {"http_5xx": 2, "latency_ms": {"p95": 400}}
    assert stress_floci.breach_value("errors", {"Threshold": 5}, load) == 5
    assert stress_floci.breach_value("latency", {"Threshold": 1000}, load) == 1250
    assert stress_floci.breach_value("cpu", {"Threshold": 75}, load) == 90


def test_set_alarm_publishes_metric_state_and_notification():
    cloudwatch = Mock()
    sns = Mock()
    sns.publish.return_value = {"MessageId": "message-1"}
    alarm = {
        "AlarmName": "portal-latency",
        "Dimensions": [{"Name": "Environment", "Value": "production"}],
        "MetricName": "Latency",
        "Namespace": "ArmyPersonnelPortal",
    }

    result = stress_floci.set_alarm(
        cloudwatch,
        sns,
        "arn:topic",
        "latency",
        alarm,
        1250,
        "ALARM",
        {"requests": 500},
    )

    assert result["message_id"] == "message-1"
    cloudwatch.put_metric_data.assert_called_once()
    state_call = cloudwatch.set_alarm_state.call_args.kwargs
    assert state_call["AlarmName"] == "portal-latency"
    assert state_call["StateValue"] == "ALARM"
    assert "does not evaluate metric alarms automatically" in state_call["StateReason"]
    sns.publish.assert_called_once()

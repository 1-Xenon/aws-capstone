from __future__ import annotations

import json

import pytest

from scripts.validate_evidence import (
    EXPECTED_ACTIONS,
    validate_action_executions,
    validate_approval_events,
    validate_pipeline_audit,
    validate_pipeline_state,
    validate_subscription,
)


def test_pipeline_state_requires_one_successful_seven_stage_execution():
    payload = {
        "stageStates": [
            {
                "stageName": stage,
                "latestExecution": {
                    "status": "Succeeded",
                    "pipelineExecutionId": "execution-1",
                },
            }
            for stage, _ in EXPECTED_ACTIONS
        ]
    }
    assert validate_pipeline_state(payload) == "execution-1"
    payload["stageStates"][-1]["latestExecution"]["pipelineExecutionId"] = "execution-2"
    with pytest.raises(ValueError, match="one pipeline execution"):
        validate_pipeline_state(payload)


def test_action_evidence_resolves_the_exact_successful_deployment():
    details = []
    for stage, action in EXPECTED_ACTIONS:
        item = {"stageName": stage, "actionName": action, "status": "Succeeded"}
        if (stage, action) == ("Deploy", "EcsBlueGreen"):
            item["output"] = {
                "executionResult": {"externalExecutionId": "d-EXACTDEPLOYMENT"}
            }
        details.append(item)
    deployment_id, summary = validate_action_executions(
        {"actionExecutionDetails": details}
    )
    assert deployment_id == "d-EXACTDEPLOYMENT"
    assert "Approval | AdministratorApproval | Succeeded" in summary


def test_action_evidence_rejects_an_incomplete_action_set():
    with pytest.raises(ValueError, match="unexpected action set"):
        validate_action_executions({"actionExecutionDetails": []})


def test_pipeline_audit_requires_every_successful_action_event():
    pipeline = "army-personnel-portal-production"
    execution_id = "execution-1"
    events = []
    for stage, action in EXPECTED_ACTIONS:
        events.append(
            {
                "message": json.dumps(
                    {
                        "detail-type": "CodePipeline Action Execution State Change",
                        "time": "2026-07-13T00:00:00Z",
                        "detail": {
                            "pipeline": pipeline,
                            "execution-id": execution_id,
                            "stage": stage,
                            "action": action,
                            "state": "SUCCEEDED",
                        },
                    }
                )
            }
        )
    summary = validate_pipeline_audit({"events": events}, pipeline, execution_id)
    assert "Verify | HealthAndAlarms | SUCCEEDED" in summary
    with pytest.raises(ValueError, match="lacks successful events"):
        validate_pipeline_audit({"events": events[:-1]}, pipeline, execution_id)


def test_subscription_requires_the_configured_confirmed_email():
    payload = {
        "Subscriptions": [
            {
                "Protocol": "email",
                "Endpoint": "lead@example.com",
                "SubscriptionArn": "arn:aws:sns:ap-southeast-1:123:approval:abc",
            }
        ]
    }
    assert "lead@example.com" in validate_subscription(payload, "lead@example.com")
    with pytest.raises(ValueError, match="not found"):
        validate_subscription(payload, "someone-else@example.com")


def test_approval_requires_exact_approved_stage_and_action():
    pipeline = "army-personnel-portal-production"
    event = {
        "EventTime": "2026-07-13T00:01:00Z",
        "Username": "team-lead",
        "EventId": "event-1",
        "CloudTrailEvent": json.dumps(
            {
                "eventName": "PutApprovalResult",
                "requestParameters": {
                    "pipelineName": pipeline,
                    "stageName": "Approval",
                    "actionName": "AdministratorApproval",
                    "result": {"status": "Approved"},
                },
            }
        ),
    }
    assert "team-lead" in validate_approval_events({"Events": [event]}, pipeline)
    rejected = json.loads(event["CloudTrailEvent"])
    rejected["requestParameters"]["result"]["status"] = "Rejected"
    event["CloudTrailEvent"] = json.dumps(rejected)
    with pytest.raises(ValueError, match="no exact Approved"):
        validate_approval_events({"Events": [event]}, pipeline)

from unittest.mock import Mock

import pytest

from scripts import run_floci_pipeline


def test_endpoint_guard_accepts_loopback(monkeypatch):
    monkeypatch.setenv("FLOCI_ENDPOINT_URL", "http://127.0.0.1:4566")
    assert run_floci_pipeline.endpoint_url() == "http://127.0.0.1:4566"


def test_endpoint_guard_rejects_real_aws_host(monkeypatch):
    monkeypatch.setenv(
        "FLOCI_ENDPOINT_URL", "https://codepipeline.ap-southeast-1.amazonaws.com"
    )
    with pytest.raises(RuntimeError, match="refuses non-local"):
        run_floci_pipeline.endpoint_url()


def test_action_states_flattens_every_stage_action():
    client = Mock()
    client.get_pipeline_state.return_value = {
        "stageStates": [
            {
                "stageName": "Approval",
                "actionStates": [
                    {
                        "actionName": "NotifyAdministrator",
                        "latestExecution": {"status": "Succeeded"},
                    },
                    {
                        "actionName": "AdministratorApproval",
                        "latestExecution": {"status": "InProgress", "token": "t"},
                    },
                ],
            }
        ]
    }
    states = run_floci_pipeline.action_states(client, "portal")
    assert [(item["action"], item["execution"]["status"]) for item in states] == [
        ("NotifyAdministrator", "Succeeded"),
        ("AdministratorApproval", "InProgress"),
    ]

from unittest.mock import Mock, call

import pytest

from scripts import floci_pipeline


def set_delivery_environment(monkeypatch):
    values = {
        "AWS_ENDPOINT_URL": "http://floci:4566",
        "ECR_REPOSITORY_NAME": "portal",
        "ECR_REPOSITORY_URI": "localhost:5100/000/region/portal",
        "ECS_CLUSTER": "portal-cluster",
        "ECS_SERVICE": "portal-service",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)


def test_latest_published_image_uses_highest_build_tag(monkeypatch):
    set_delivery_environment(monkeypatch)
    ecr = Mock()
    ecr.describe_images.return_value = {
        "imageDetails": [
            {"imageTags": ["floci-2"], "imagePushedAt": "same"},
            {"imageTags": ["floci-11"], "imagePushedAt": "same"},
            {"imageTags": ["floci-3"], "imagePushedAt": "same"},
        ]
    }
    monkeypatch.setattr(floci_pipeline, "aws_client", lambda service: ecr)

    assert (
        floci_pipeline.latest_published_image()
        == "localhost:5100/000/region/portal:floci-11"
    )


def test_latest_published_image_requires_a_tag(monkeypatch):
    set_delivery_environment(monkeypatch)
    ecr = Mock()
    ecr.describe_images.return_value = {"imageDetails": []}
    monkeypatch.setattr(floci_pipeline, "aws_client", lambda service: ecr)

    with pytest.raises(RuntimeError, match="has no tagged images"):
        floci_pipeline.latest_published_image()


def test_register_task_definition_replaces_image_and_server_fields(monkeypatch):
    set_delivery_environment(monkeypatch)
    ecs = Mock()
    ecs.describe_services.return_value = {"services": [{"taskDefinition": "portal:1"}]}
    ecs.describe_task_definition.return_value = {
        "taskDefinition": {
            "family": "portal",
            "revision": 1,
            "status": "ACTIVE",
            "taskDefinitionArn": "portal:1",
            "containerDefinitions": [{"name": "web", "image": "portal:old"}],
        }
    }
    ecs.register_task_definition.return_value = {
        "taskDefinition": {"taskDefinitionArn": "portal:2"}
    }
    monkeypatch.setattr(floci_pipeline, "aws_client", lambda service: ecs)

    result = floci_pipeline.register_task_definition("portal:new")

    assert result == "portal:2"
    ecs.register_task_definition.assert_called_once_with(
        family="portal",
        containerDefinitions=[{"name": "web", "image": "portal:new"}],
    )


def test_rollout_stops_before_starting_replacement(monkeypatch):
    ecs = Mock()
    ecs.describe_services.return_value = {"services": [{"desiredCount": 1}]}
    monkeypatch.setattr(floci_pipeline, "aws_client", lambda service: ecs)
    wait = Mock()
    monkeypatch.setattr(floci_pipeline, "wait_for_service", wait)

    floci_pipeline.roll_out_local_service(
        "portal-cluster", "portal-service", "portal:1", "portal:2"
    )

    assert ecs.update_service.call_args_list == [
        call(
            cluster="portal-cluster",
            service="portal-service",
            desiredCount=0,
        ),
        call(
            cluster="portal-cluster",
            service="portal-service",
            taskDefinition="portal:2",
            desiredCount=1,
        ),
    ]
    assert wait.call_args_list == [
        call(ecs, "portal-cluster", "portal-service", 0),
        call(
            ecs,
            "portal-cluster",
            "portal-service",
            1,
            task_definition="portal:2",
        ),
    ]

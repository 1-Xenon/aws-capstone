#!/usr/bin/env python3
"""Local delivery adapters for Floci's executable pipeline gaps.

Production continues to use the native CodeDeployToECS action declared in the
CloudFormation template. Floci 1.5.33 cannot pass a CodeBuild output artifact
to CodeDeploy and its CodeDeploy pipeline adapter submits an S3 revision while
its ECS deployment engine accepts AppSpecContent. The local pipeline invokes
these commands from real Docker-backed CodeBuild projects to bridge that gap.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any
from urllib.request import urlopen

import boto3


TERMINAL_DEPLOYMENT_STATES = {"Failed", "Stopped", "Succeeded"}
TASK_DEFINITION_SERVER_FIELDS = {
    "compatibilities",
    "deregisteredAt",
    "deregisteredBy",
    "registeredAt",
    "registeredBy",
    "requiresAttributes",
    "revision",
    "status",
    "taskDefinitionArn",
}


def latest_published_image() -> str:
    repository_name = required_environment("ECR_REPOSITORY_NAME")
    repository_uri = required_environment("ECR_REPOSITORY_URI")
    details = aws_client("ecr").describe_images(repositoryName=repository_name)[
        "imageDetails"
    ]
    tags = [tag for item in details for tag in item.get("imageTags", [])]
    if not tags:
        raise RuntimeError(f"ECR repository {repository_name} has no tagged images")

    def tag_order(tag: str) -> tuple[int, int | str]:
        build_number = tag.removeprefix("floci-")
        if tag.startswith("floci-") and build_number.isdigit():
            return (1, int(build_number))
        return (0, tag)

    tag = max(tags, key=tag_order)
    return f"{repository_uri}:{tag}"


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


def current_task_definition(cluster: str, service: str) -> str:
    services = aws_client("ecs").describe_services(
        cluster=cluster,
        services=[service],
    )["services"]
    if not services:
        raise RuntimeError(f"ECS service {cluster}/{service} was not found")
    return services[0]["taskDefinition"]


def ecs_appspec(task_definition: str) -> str:
    return json.dumps(
        {
            "version": 0.0,
            "Resources": [
                {
                    "TargetService": {
                        "Type": "AWS::ECS::Service",
                        "Properties": {
                            "TaskDefinition": task_definition,
                            "LoadBalancerInfo": {
                                "ContainerName": "web",
                                "ContainerPort": 8080,
                            },
                            "PlatformVersion": "LATEST",
                        },
                    }
                }
            ],
        },
        separators=(",", ":"),
    )


def render_task_definition(output_path: Path) -> dict[str, Any]:
    task_definition_arn = current_task_definition(
        required_environment("ECS_CLUSTER"),
        required_environment("ECS_SERVICE"),
    )
    task_definition = aws_client("ecs").describe_task_definition(
        taskDefinition=task_definition_arn
    )["taskDefinition"]
    for field in TASK_DEFINITION_SERVER_FIELDS:
        task_definition.pop(field, None)
    web = next(
        item
        for item in task_definition["containerDefinitions"]
        if item["name"] == "web"
    )
    web["image"] = "<IMAGE1_NAME>"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(task_definition, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return {
        "output": str(output_path),
        "task_definition": task_definition_arn,
    }


def register_task_definition(image_uri: str) -> str:
    ecs = aws_client("ecs")
    current_arn = current_task_definition(
        required_environment("ECS_CLUSTER"),
        required_environment("ECS_SERVICE"),
    )
    task_definition = ecs.describe_task_definition(taskDefinition=current_arn)[
        "taskDefinition"
    ]
    for field in TASK_DEFINITION_SERVER_FIELDS:
        task_definition.pop(field, None)
    web = next(
        item
        for item in task_definition["containerDefinitions"]
        if item["name"] == "web"
    )
    web["image"] = image_uri
    return ecs.register_task_definition(**task_definition)["taskDefinition"][
        "taskDefinitionArn"
    ]


def wait_for_service(
    ecs,
    cluster: str,
    service: str,
    running_count: int,
    task_definition: str | None = None,
    timeout: float = 90,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while True:
        service_info = ecs.describe_services(cluster=cluster, services=[service])[
            "services"
        ][0]
        task_matches = task_definition is None or (
            service_info["taskDefinition"] == task_definition
        )
        if (
            service_info["runningCount"] == running_count
            and service_info["pendingCount"] == 0
            and task_matches
        ):
            return service_info
        if time.monotonic() >= deadline:
            raise RuntimeError(
                f"ECS service {cluster}/{service} did not reach "
                f"running={running_count}, taskDefinition={task_definition}"
            )
        time.sleep(0.5)


def roll_out_local_service(
    cluster: str,
    service: str,
    previous_task_definition: str,
    task_definition: str,
) -> None:
    """Apply the promoted task set to Floci's Docker-backed ECS service.

    Floci 1.5.33 models CodeDeploy task sets but does not reconcile task-set
    scale into running Docker tasks. A stop/start update makes the promoted
    revision executable locally and rolls back if the replacement cannot run.
    """

    ecs = aws_client("ecs")
    service_info = ecs.describe_services(cluster=cluster, services=[service])[
        "services"
    ][0]
    desired_count = service_info["desiredCount"]
    try:
        ecs.update_service(cluster=cluster, service=service, desiredCount=0)
        wait_for_service(ecs, cluster, service, 0)
        ecs.update_service(
            cluster=cluster,
            service=service,
            taskDefinition=task_definition,
            desiredCount=desired_count,
        )
        wait_for_service(
            ecs,
            cluster,
            service,
            desired_count,
            task_definition=task_definition,
        )
    except Exception:
        ecs.update_service(cluster=cluster, service=service, desiredCount=0)
        wait_for_service(ecs, cluster, service, 0)
        ecs.update_service(
            cluster=cluster,
            service=service,
            taskDefinition=previous_task_definition,
            desiredCount=desired_count,
        )
        wait_for_service(
            ecs,
            cluster,
            service,
            desired_count,
            task_definition=previous_task_definition,
        )
        raise


def deploy(output_path: Path) -> dict[str, Any]:
    cluster = required_environment("ECS_CLUSTER")
    service = required_environment("ECS_SERVICE")
    application = required_environment("CODEDEPLOY_APPLICATION")
    deployment_group = required_environment("CODEDEPLOY_GROUP")
    previous_task_definition = current_task_definition(cluster, service)
    image_uri = latest_published_image()
    task_definition = register_task_definition(image_uri)
    client = aws_client("codedeploy")
    deployment_id = client.create_deployment(
        applicationName=application,
        deploymentGroupName=deployment_group,
        revision={
            "revisionType": "AppSpecContent",
            "appSpecContent": {"content": ecs_appspec(task_definition)},
        },
        description=(
            "Local Floci adapter for the production CodeDeployToECS pipeline action"
        ),
    )["deploymentId"]

    deadline = time.monotonic() + 120
    deployment_info: dict[str, Any]
    while True:
        deployment_info = client.get_deployment(deploymentId=deployment_id)[
            "deploymentInfo"
        ]
        if deployment_info["status"] in TERMINAL_DEPLOYMENT_STATES:
            break
        if time.monotonic() >= deadline:
            raise RuntimeError(f"CodeDeploy deployment {deployment_id} timed out")
        time.sleep(0.5)

    result = {
        "application": application,
        "deployment_group": deployment_group,
        "deployment_id": deployment_id,
        "image": image_uri,
        "previous_task_definition": previous_task_definition,
        "status": deployment_info["status"],
        "task_definition": task_definition,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if deployment_info["status"] != "Succeeded":
        raise RuntimeError(
            f"CodeDeploy deployment {deployment_id} finished with "
            f"{deployment_info['status']}: "
            f"{deployment_info.get('errorInformation', {})}"
        )
    roll_out_local_service(
        cluster,
        service,
        previous_task_definition,
        task_definition,
    )
    return result


def read_health(url: str) -> dict[str, Any]:
    with urlopen(url, timeout=10) as response:  # nosec B310
        if response.status != 200:
            raise RuntimeError(f"{url} returned HTTP {response.status}")
        return json.loads(response.read().decode("utf-8"))


def verify(output_path: Path) -> dict[str, Any]:
    cluster = required_environment("ECS_CLUSTER")
    service = required_environment("ECS_SERVICE")
    portal_health_url = required_environment("PORTAL_HEALTH_URL")
    gateway_health_url = required_environment("AUTH_GATEWAY_HEALTH_URL")

    ecs = aws_client("ecs")
    service_info = ecs.describe_services(cluster=cluster, services=[service])[
        "services"
    ][0]
    task_sets = ecs.describe_task_sets(cluster=cluster, service=service)["taskSets"]
    primary_task_sets = [item for item in task_sets if item["status"] == "PRIMARY"]
    if service_info["runningCount"] < 1 or service_info["pendingCount"] != 0:
        raise RuntimeError(
            f"ECS service is not stable: running={service_info['runningCount']} "
            f"pending={service_info['pendingCount']}"
        )
    if len(primary_task_sets) != 1:
        raise RuntimeError(
            f"Expected one primary CodeDeploy task set, found {len(primary_task_sets)}"
        )
    if primary_task_sets[0]["taskDefinition"] != service_info["taskDefinition"]:
        raise RuntimeError(
            "The primary CodeDeploy task set is not the running service revision"
        )

    task_definition = ecs.describe_task_definition(
        taskDefinition=service_info["taskDefinition"]
    )["taskDefinition"]
    web = next(
        item
        for item in task_definition["containerDefinitions"]
        if item["name"] == "web"
    )
    expected_image = latest_published_image()
    if web["image"] != expected_image:
        raise RuntimeError(
            f"Running ECS image {web['image']} is not latest ECR image {expected_image}"
        )

    deployments = aws_client("codedeploy").list_deployments(
        applicationName=required_environment("CODEDEPLOY_APPLICATION"),
        deploymentGroupName=required_environment("CODEDEPLOY_GROUP"),
        includeOnlyStatuses=["Succeeded"],
    )["deployments"]
    if not deployments:
        raise RuntimeError("No successful local CodeDeploy deployment was found")

    result = {
        "auth_gateway": read_health(gateway_health_url),
        "deployment_id": deployments[0],
        "ecs": {
            "cluster": cluster,
            "pending_count": service_info["pendingCount"],
            "primary_task_set": primary_task_sets[0]["taskSetArn"],
            "running_count": service_info["runningCount"],
            "service": service,
            "task_definition": service_info["taskDefinition"],
        },
        "image": web["image"],
        "portal": read_health(portal_health_url),
        "status": "passed",
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    deploy_parser = subparsers.add_parser("deploy")
    deploy_parser.add_argument(
        "--output",
        type=Path,
        default=Path("reports/deployment.json"),
    )
    render_parser = subparsers.add_parser("render")
    render_parser.add_argument(
        "--output",
        type=Path,
        default=Path("taskdef.json"),
    )
    verify_parser = subparsers.add_parser("verify")
    verify_parser.add_argument(
        "--output",
        type=Path,
        default=Path("evidence/live/post-deploy/floci-verification.json"),
    )
    return parser.parse_args()


if __name__ == "__main__":
    arguments = parse_args()
    actions = {
        "deploy": deploy,
        "render": render_task_definition,
        "verify": verify,
    }
    action = actions[arguments.command]
    print(json.dumps(action(arguments.output), indent=2))

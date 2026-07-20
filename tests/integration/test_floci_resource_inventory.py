from __future__ import annotations

import json
import os

import boto3
import pytest


pytestmark = [pytest.mark.integration, pytest.mark.floci]


def aws_client(service: str, endpoint: str):
    return boto3.client(
        service,
        endpoint_url=endpoint,
        region_name="ap-southeast-1",
        aws_access_key_id="testing",
        aws_secret_access_key="testing",
    )


def test_generated_inventory_labels_every_cloudformation_placeholder():
    endpoint = os.getenv("FLOCI_ENDPOINT_URL")
    if not endpoint or not os.getenv("FLOCI_OPERATIONS_URL"):
        pytest.skip("run the full Floci Compose stack to verify its inventory")
    stack_name = os.getenv(
        "PORTAL_FLOCI_STACK_NAME", "army-personnel-portal-local-full"
    )
    cloudformation = aws_client("cloudformation", endpoint)
    resources = cloudformation.list_stack_resources(StackName=stack_name)[
        "StackResourceSummaries"
    ]
    artifact_bucket = next(
        item["PhysicalResourceId"]
        for item in resources
        if item["LogicalResourceId"] == "ArtifactBucket"
    )
    response = aws_client("s3", endpoint).get_object(
        Bucket=artifact_bucket,
        Key="local/evidence/floci-resource-inventory.json",
    )
    inventory = json.loads(response["Body"].read())
    placeholders = inventory["placeholders"]

    assert inventory["stack_name"] == stack_name
    assert inventory["placeholder_count"] == len(placeholders) > 0
    assert inventory["unacknowledged_placeholder_count"] == 0
    assert all(item["acknowledged"] for item in placeholders)
    assert all(
        item["classification"] in {"local-stub", "synthetic"} for item in placeholders
    )
    assert {
        "Database",
        "EcsService",
        "OperationsDashboard",
        "ServiceScalableTarget",
        "UserPoolDomain",
    } <= {item["logical_id"] for item in placeholders}

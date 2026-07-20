from __future__ import annotations

import json
import os
import time
import uuid
from urllib.error import URLError
from urllib.request import urlopen

import pytest

from portal.aws import (
    CognitoDirectory,
    SecretsStore,
    SnsNotifier,
    create_aws_client,
)


REGION = "ap-southeast-1"
pytestmark = [pytest.mark.integration, pytest.mark.floci]


@pytest.fixture(scope="module")
def floci_config():
    endpoint_url = os.getenv("FLOCI_ENDPOINT_URL")
    if not endpoint_url:
        pytest.skip("set FLOCI_ENDPOINT_URL to run the Floci contract tests")

    health_url = f"{endpoint_url.rstrip('/')}/_floci/health"
    deadline = time.monotonic() + 30
    while True:
        try:
            with urlopen(health_url, timeout=2) as response:  # nosec B310
                if response.status == 200:
                    break
        except (OSError, URLError):
            pass
        if time.monotonic() >= deadline:
            pytest.fail(f"Floci did not become healthy at {health_url}")
        time.sleep(0.5)

    return {
        "AWS_REGION": REGION,
        "AWS_ENDPOINT_URL": endpoint_url,
        "AWS_ACCESS_KEY_ID": "testing",
        "AWS_SECRET_ACCESS_KEY": "testing",
    }


def test_floci_secrets_manager_exercises_the_real_http_adapter(floci_config):
    client = create_aws_client("secretsmanager", floci_config)
    name = f"portal/test/{uuid.uuid4().hex}"
    client.create_secret(
        Name=name,
        SecretString=json.dumps({"username": "portal"}),
    )
    try:
        assert SecretsStore(client).get_json(name) == {"username": "portal"}
        client.put_secret_value(SecretId=name, SecretString='["not-an-object"]')
        with pytest.raises(ValueError, match="JSON object"):
            SecretsStore(client).get_json(name)
    finally:
        client.delete_secret(SecretId=name, ForceDeleteWithoutRecovery=True)


def test_floci_sns_exercises_the_real_http_adapter(floci_config):
    client = create_aws_client("sns", floci_config)
    topic_arn = client.create_topic(Name=f"portal-{uuid.uuid4().hex}")["TopicArn"]
    try:
        message_id = SnsNotifier(client, topic_arn).deployment_approval_requested(
            "release-floci"
        )
        assert message_id
    finally:
        client.delete_topic(TopicArn=topic_arn)


def test_floci_cognito_exercises_the_real_http_adapter(floci_config):
    client = create_aws_client("cognito-idp", floci_config)
    pool_id = client.create_user_pool(PoolName=f"portal-{uuid.uuid4().hex}")[
        "UserPool"
    ]["Id"]
    try:
        client.create_group(GroupName="Officer", UserPoolId=pool_id)
        directory = CognitoDirectory(client, pool_id)
        directory.provision("maya@example.test", "Officer")
        groups = client.admin_list_groups_for_user(
            Username="maya@example.test", UserPoolId=pool_id
        )["Groups"]
        assert [group["GroupName"] for group in groups] == ["Officer"]
    finally:
        client.delete_user_pool(UserPoolId=pool_id)

from __future__ import annotations

import json

import pytest
from moto import mock_aws

from portal.aws import (
    CognitoDirectory,
    SecretsStore,
    SnsNotifier,
    create_aws_client,
)


REGION = "ap-southeast-1"


def moto_client(service_name):
    return create_aws_client(service_name, {"AWS_REGION": REGION})


@pytest.mark.integration
@mock_aws
def test_secrets_store_reads_json_secret(monkeypatch):
    monkeypatch.setenv("AWS_ENDPOINT_URL", "http://127.0.0.1:9")
    client = moto_client("secretsmanager")
    client.create_secret(
        Name="portal/database", SecretString=json.dumps({"username": "portal"})
    )
    secret = SecretsStore(client).get_json("portal/database")
    assert secret["username"] == "portal"


@pytest.mark.integration
@mock_aws
def test_secrets_store_rejects_non_object_secret():
    client = moto_client("secretsmanager")
    client.create_secret(Name="portal/bad", SecretString='["not", "an", "object"]')
    with pytest.raises(ValueError, match="JSON object"):
        SecretsStore(client).get_json("portal/bad")


@pytest.mark.integration
@mock_aws
def test_sns_notifier_publishes_approval_message():
    client = moto_client("sns")
    topic_arn = client.create_topic(Name="portal-approvals")["TopicArn"]
    message_id = SnsNotifier(client, topic_arn).deployment_approval_requested(
        "release-42"
    )
    assert message_id


@pytest.mark.integration
@mock_aws
def test_cognito_directory_creates_user_in_expected_group():
    client = moto_client("cognito-idp")
    pool_id = client.create_user_pool(PoolName="portal")["UserPool"]["Id"]
    client.create_group(GroupName="Officer", UserPoolId=pool_id)
    directory = CognitoDirectory(client, pool_id)
    directory.provision("maya@example.test", "Officer")
    groups = client.admin_list_groups_for_user(
        Username="maya@example.test", UserPoolId=pool_id
    )["Groups"]
    assert [group["GroupName"] for group in groups] == ["Officer"]


@pytest.mark.integration
@mock_aws
def test_cognito_directory_supports_administrator_group():
    client = moto_client("cognito-idp")
    pool_id = client.create_user_pool(PoolName="portal")["UserPool"]["Id"]
    client.create_group(GroupName="Administrator", UserPoolId=pool_id)
    directory = CognitoDirectory(client, pool_id)
    directory.provision("admin@example.test", "Administrator")
    groups = client.admin_list_groups_for_user(
        Username="admin@example.test", UserPoolId=pool_id
    )["Groups"]
    assert [group["GroupName"] for group in groups] == ["Administrator"]


@pytest.mark.integration
@mock_aws
def test_cognito_directory_rejects_unknown_role_before_aws_call():
    client = moto_client("cognito-idp")
    pool_id = client.create_user_pool(PoolName="portal")["UserPool"]["Id"]
    with pytest.raises(ValueError, match="role"):
        CognitoDirectory(client, pool_id).provision("alex@example.test", "Root")

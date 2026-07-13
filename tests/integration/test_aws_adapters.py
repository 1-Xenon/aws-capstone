from __future__ import annotations

import json

import boto3
import pytest
from moto import mock_aws

from portal.aws import CognitoDirectory, SecretsStore, SnsNotifier


REGION = "ap-southeast-1"


@pytest.mark.integration
@mock_aws
def test_secrets_store_reads_json_secret():
    client = boto3.client("secretsmanager", region_name=REGION)
    client.create_secret(
        Name="portal/database", SecretString=json.dumps({"username": "portal"})
    )
    secret = SecretsStore(client).get_json("portal/database")
    assert secret["username"] == "portal"


@pytest.mark.integration
@mock_aws
def test_secrets_store_rejects_non_object_secret():
    client = boto3.client("secretsmanager", region_name=REGION)
    client.create_secret(Name="portal/bad", SecretString='["not", "an", "object"]')
    with pytest.raises(ValueError, match="JSON object"):
        SecretsStore(client).get_json("portal/bad")


@pytest.mark.integration
@mock_aws
def test_sns_notifier_publishes_approval_message():
    client = boto3.client("sns", region_name=REGION)
    topic_arn = client.create_topic(Name="portal-approvals")["TopicArn"]
    message_id = SnsNotifier(client, topic_arn).deployment_approval_requested(
        "release-42"
    )
    assert message_id


@pytest.mark.integration
@mock_aws
def test_cognito_directory_creates_user_in_expected_group():
    client = boto3.client("cognito-idp", region_name=REGION)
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
def test_cognito_directory_rejects_unknown_role_before_aws_call():
    client = boto3.client("cognito-idp", region_name=REGION)
    pool_id = client.create_user_pool(PoolName="portal")["UserPool"]["Id"]
    with pytest.raises(ValueError, match="role"):
        CognitoDirectory(client, pool_id).provision("alex@example.test", "Root")


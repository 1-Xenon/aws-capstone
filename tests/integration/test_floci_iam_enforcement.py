from __future__ import annotations

import json
import os
import uuid

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
import pytest


pytestmark = [pytest.mark.integration, pytest.mark.floci, pytest.mark.floci_iam]


@pytest.fixture(scope="module")
def iam_enforced_endpoint():
    endpoint = os.getenv("FLOCI_ENDPOINT_URL")
    if not endpoint or os.getenv("FLOCI_IAM_ENFORCEMENT") != "true":
        pytest.skip("run scripts/test_floci_iam.py to enable IAM enforcement")
    return endpoint


def client(service: str, endpoint: str, **credentials):
    return boto3.client(
        service,
        endpoint_url=endpoint,
        region_name="ap-southeast-1",
        config=Config(s3={"addressing_style": "path"}),
        **credentials,
    )


def error_code(error: ClientError) -> str:
    return str(error.response["Error"]["Code"])


def test_restricted_service_role_allows_declared_s3_work_and_denies_other_calls(
    iam_enforced_endpoint,
):
    root_credentials = {
        "aws_access_key_id": "testing",
        "aws_secret_access_key": "testing",
    }
    iam = client("iam", iam_enforced_endpoint, **root_credentials)
    sts = client("sts", iam_enforced_endpoint, **root_credentials)
    root_s3 = client("s3", iam_enforced_endpoint, **root_credentials)
    suffix = uuid.uuid4().hex[:10]
    role_name = f"portal-build-test-{suffix}"
    policy_name = "PortalBuildArtifacts"
    bucket = f"portal-iam-enforcement-{suffix}"
    trust = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"AWS": "arn:aws:iam::000000000000:root"},
                "Action": "sts:AssumeRole",
            }
        ],
    }
    policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": [
                    "s3:ListAllMyBuckets",
                    "s3:GetObject",
                    "s3:PutObject",
                ],
                "Resource": "*",
            },
            {
                "Effect": "Deny",
                "Action": "s3:DeleteBucket",
                "Resource": "*",
            },
        ],
    }

    root_s3.create_bucket(
        Bucket=bucket,
        CreateBucketConfiguration={"LocationConstraint": "ap-southeast-1"},
    )
    role_arn = iam.create_role(
        RoleName=role_name,
        AssumeRolePolicyDocument=json.dumps(trust),
    )["Role"]["Arn"]
    iam.put_role_policy(
        RoleName=role_name,
        PolicyName=policy_name,
        PolicyDocument=json.dumps(policy),
    )
    try:
        assumed = sts.assume_role(
            RoleArn=role_arn,
            RoleSessionName="codebuild-enforcement-test",
        )["Credentials"]
        role_credentials = {
            "aws_access_key_id": assumed["AccessKeyId"],
            "aws_secret_access_key": assumed["SecretAccessKey"],
            "aws_session_token": assumed["SessionToken"],
        }
        role_s3 = client("s3", iam_enforced_endpoint, **role_credentials)
        role_sns = client("sns", iam_enforced_endpoint, **role_credentials)

        assert bucket in {item["Name"] for item in role_s3.list_buckets()["Buckets"]}
        role_s3.put_object(Bucket=bucket, Key="artifact.txt", Body=b"verified")
        assert (
            role_s3.get_object(Bucket=bucket, Key="artifact.txt")["Body"].read()
            == b"verified"
        )

        with pytest.raises(ClientError) as implicit_deny:
            role_sns.list_topics()
        assert error_code(implicit_deny.value) in {
            "AccessDenied",
            "AccessDeniedException",
        }

        with pytest.raises(ClientError) as explicit_deny:
            role_s3.delete_bucket(Bucket=bucket)
        assert error_code(explicit_deny.value) in {
            "AccessDenied",
            "AccessDeniedException",
        }
    finally:
        try:
            root_s3.delete_object(Bucket=bucket, Key="artifact.txt")
        except ClientError:
            pass
        root_s3.delete_bucket(Bucket=bucket)
        iam.delete_role_policy(RoleName=role_name, PolicyName=policy_name)
        iam.delete_role(RoleName=role_name)

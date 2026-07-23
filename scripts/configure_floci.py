#!/usr/bin/env python3
"""Seed the AWS resources required by the portal in a local Floci instance."""

from __future__ import annotations

import json
import os
import re
import time
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import boto3
from botocore.exceptions import ClientError


SYNTHETIC_PHYSICAL_ID = re.compile(r"^(?P<logical_id>.+)-[0-9a-f]{8}$")
INVENTORY_KEY = "local/evidence/floci-resource-inventory.json"
PROVIDER_BACKED_PLACEHOLDER_ID_TYPES = {
    # Floci 1.5.33 creates the EC2 route through Ec2Service, but routes do not
    # have an AWS resource ID, so the provider deliberately uses this same ID
    # shape. Excluding it prevents a false synthetic classification.
    "AWS::EC2::Route",
}

# These decisions describe what this project does with a CloudFormation
# placeholder.
# The detector itself is runtime-driven: Floci assigns unsupported resources a
# LogicalId-<8 hex> physical ID and deliberate local replacements use AWS::Floci::*.
LOCAL_RESOURCE_HANDLING = {
    "InternetGatewayAttachment": (
        "topology-only",
        "Floci records the VPC topology; the shared Docker network is the "
        "local transport.",
    ),
    "PublicNetworkAcl": (
        "topology-only",
        "Network ACL intent remains in production CloudFormation; Docker does "
        "not enforce it.",
    ),
    "AppNetworkAcl": (
        "topology-only",
        "Network ACL intent remains in production CloudFormation; Docker does "
        "not enforce it.",
    ),
    "DatabaseNetworkAcl": (
        "topology-only",
        "Network ACL intent remains in production CloudFormation; Docker does "
        "not enforce it.",
    ),
    "UserGroup": (
        "direct-api-substitute",
        "The bootstrap creates and verifies the User group through Cognito APIs.",
    ),
    "OfficerGroup": (
        "direct-api-substitute",
        "The bootstrap creates and verifies the Officer group through Cognito APIs.",
    ),
    "AdministratorGroup": (
        "direct-api-substitute",
        "The bootstrap creates and verifies the Administrator group through "
        "Cognito APIs.",
    ),
    "UserPoolDomain": (
        "application-substitute",
        "The local authentication gateway replaces the unavailable hosted UI "
        "and domain.",
    ),
    "EcsLaunchTemplate": (
        "topology-only",
        "EC2 stays in mock mode; the local ECS runtime uses Docker directly.",
    ),
    "EcsAutoScalingGroup": (
        "direct-api-substitute",
        "The bootstrap creates a direct EC2 Auto Scaling control-plane resource.",
    ),
    "Database": (
        "direct-api-substitute",
        "The bootstrap starts a real Floci-managed PostgreSQL RDS container.",
    ),
    "TaskDefinition": (
        "direct-api-substitute",
        "The bootstrap registers the executable portal task definition through "
        "ECS APIs.",
    ),
    "EcsService": (
        "direct-api-substitute",
        "The bootstrap runs the portal as a real Floci ECS service and Docker task.",
    ),
    "EcsCapacityProvider": (
        "local-runtime-substitute",
        "The local ECS service uses EC2 launch type without a capacity-provider "
        "strategy.",
    ),
    "EcsClusterCapacityAssociation": (
        "local-runtime-substitute",
        "The local ECS service uses EC2 launch type without a capacity-provider "
        "association.",
    ),
    "CodeDeployApplication": (
        "direct-api-substitute",
        "The bootstrap creates the CodeDeploy application through the direct API.",
    ),
    "CodeDeployDeploymentGroup": (
        "direct-api-substitute",
        "The bootstrap creates and exercises the ECS deployment group through "
        "the direct API.",
    ),
    "BuildProject": (
        "direct-api-substitute",
        "The bootstrap creates an executable local CodeBuild project.",
    ),
    "SecurityProject": (
        "direct-api-substitute",
        "The bootstrap creates an executable local CodeBuild security project.",
    ),
    "IntegrationProject": (
        "direct-api-substitute",
        "The bootstrap creates an executable local CodeBuild integration project.",
    ),
    "VerificationProject": (
        "direct-api-substitute",
        "The bootstrap creates an executable local CodeBuild verification project.",
    ),
    "ServiceScalableTarget": (
        "application-substitute",
        "The operations probe changes a real shadow ECS service's desired count.",
    ),
    "ServiceScalingPolicy": (
        "application-substitute",
        "The operations probe deterministically drives scale-out and recovery.",
    ),
    "OperationsDashboard": (
        "application-substitute",
        "The local operations HTTP dashboard queries Floci metrics, logs, "
        "alarms, and pipeline state.",
    ),
    "AuditTrail": (
        "hybrid-substitute",
        "A direct CloudTrail is logging, while labelled S3 evidence replaces "
        "unavailable event recording.",
    ),
    "DeliveryPipeline": (
        "direct-api-substitute",
        "The bootstrap creates and executes a seven-stage local CodePipeline.",
    ),
    "PipelineAuditLogPolicy": (
        "application-substitute",
        "A supported EventBridge-to-SNS-to-HTTP collector records local "
        "pipeline evidence.",
    ),
}

LOCAL_RESOURCE_TYPE_HANDLING = {
    "AWS::EC2::VPCGatewayAttachment": (
        "topology-only",
        "The attachment remains production topology metadata; Docker is the "
        "local transport.",
    ),
    "AWS::EC2::NetworkAcl": (
        "topology-only",
        "The network ACL remains production topology metadata and is not a "
        "Docker firewall.",
    ),
    "AWS::EC2::NetworkAclEntry": (
        "topology-only",
        "The network ACL rule remains production metadata and is not enforced "
        "by Docker.",
    ),
    "AWS::EC2::SubnetNetworkAclAssociation": (
        "topology-only",
        "The subnet association remains production metadata and is not "
        "enforced by Docker.",
    ),
    "AWS::EC2::LaunchTemplate": (
        "topology-only",
        "The EC2 launch template remains production metadata because EC2 runs "
        "in mock mode.",
    ),
    "AWS::Cognito::UserPoolGroup": (
        "direct-api-substitute",
        "The bootstrap reconciles the Cognito group through the direct service API.",
    ),
    "AWS::Cognito::UserPoolDomain": (
        "application-substitute",
        "The local authentication gateway replaces the unavailable hosted domain.",
    ),
    "AWS::ECS::CapacityProvider": (
        "local-runtime-substitute",
        "The executable local service uses the EC2 launch type without capacity "
        "providers.",
    ),
    "AWS::ECS::ClusterCapacityProviderAssociations": (
        "local-runtime-substitute",
        "The executable local service uses the EC2 launch type without this "
        "association.",
    ),
    "AWS::CodeBuild::Project": (
        "direct-api-substitute",
        "The bootstrap reconciles executable CodeBuild projects through the "
        "direct API.",
    ),
    "AWS::CodeDeploy::Application": (
        "direct-api-substitute",
        "The bootstrap reconciles the application through the direct CodeDeploy API.",
    ),
    "AWS::CodeDeploy::DeploymentGroup": (
        "direct-api-substitute",
        "The bootstrap reconciles the deployment group through the direct "
        "CodeDeploy API.",
    ),
    "AWS::ApplicationAutoScaling::ScalableTarget": (
        "application-substitute",
        "A deterministic operations probe scales a real shadow ECS service.",
    ),
    "AWS::ApplicationAutoScaling::ScalingPolicy": (
        "application-substitute",
        "A deterministic operations probe supplies scale-out and recovery behavior.",
    ),
    "AWS::CloudWatch::Dashboard": (
        "application-substitute",
        "The operations HTTP dashboard queries the supported metrics, logs, "
        "and alarm APIs.",
    ),
    "AWS::CloudTrail::Trail": (
        "hybrid-substitute",
        "A direct trail holds configuration; labelled S3 evidence replaces "
        "unavailable recording.",
    ),
    "AWS::Logs::ResourcePolicy": (
        "application-substitute",
        "The local audit path uses EventBridge, SNS, and an HTTP collector.",
    ),
    "AWS::CodePipeline::Pipeline": (
        "direct-api-substitute",
        "The bootstrap reconciles and executes the local pipeline through the "
        "direct API.",
    ),
}


def aws_client(service_name: str):
    return boto3.client(
        service_name,
        region_name=os.getenv("AWS_DEFAULT_REGION", "ap-southeast-1"),
        endpoint_url=os.getenv("AWS_ENDPOINT_URL", "http://127.0.0.1:4566"),
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "testing"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "testing"),
    )


def missing_resource(error: ClientError) -> bool:
    return error.response.get("Error", {}).get("Code") in {
        "DBInstanceNotFound",
        "DBInstanceNotFoundFault",
        "NotFoundException",
        "RepositoryNotFoundException",
        "ResourceNotFoundException",
        "UserNotFoundException",
    }


def ensure_secret(client, secret_id: str, secret_string: str) -> str:
    try:
        response = client.get_secret_value(SecretId=secret_id)
    except ClientError as error:
        if not missing_resource(error):
            raise
        return client.create_secret(Name=secret_id, SecretString=secret_string)["ARN"]
    if response["SecretString"] != secret_string:
        client.put_secret_value(SecretId=secret_id, SecretString=secret_string)
    return response["ARN"]


def replace_resource_type(
    template: str, logical_id: str, production_type: str, local_type: str
) -> str:
    production_resource = f"  {logical_id}:\n    Type: {production_type}"
    local_resource = f"  {logical_id}:\n    Type: {local_type}"
    if production_resource not in template:
        raise RuntimeError(
            f"Could not locate {logical_id} ({production_type}) in the portal template"
        )
    return template.replace(production_resource, local_resource, 1)


def ensure_group(
    client,
    user_pool_id: str,
    name: str,
    description: str,
    precedence: int,
) -> None:
    try:
        client.get_group(UserPoolId=user_pool_id, GroupName=name)
    except ClientError as error:
        if not missing_resource(error):
            raise
        client.create_group(
            UserPoolId=user_pool_id,
            GroupName=name,
            Description=description,
            Precedence=precedence,
        )


def ensure_cognito_user(
    client,
    user_pool_id: str,
    username: str,
    password: str,
    display_name: str,
    service_number: str,
    group: str,
) -> None:
    attributes = [
        {"Name": "email", "Value": username},
        {"Name": "email_verified", "Value": "true"},
        {"Name": "name", "Value": display_name},
        {"Name": "custom:service_number", "Value": service_number},
    ]
    try:
        client.admin_get_user(UserPoolId=user_pool_id, Username=username)
    except ClientError as error:
        if not missing_resource(error):
            raise
        client.admin_create_user(
            UserPoolId=user_pool_id,
            Username=username,
            TemporaryPassword=password,
            UserAttributes=attributes,
            MessageAction="SUPPRESS",
        )
    else:
        client.admin_update_user_attributes(
            UserPoolId=user_pool_id,
            Username=username,
            UserAttributes=attributes,
        )
    client.admin_set_user_password(
        UserPoolId=user_pool_id,
        Username=username,
        Password=password,
        Permanent=True,
    )
    groups = client.admin_list_groups_for_user(
        UserPoolId=user_pool_id, Username=username
    )["Groups"]
    if group not in {item["GroupName"] for item in groups}:
        client.admin_add_user_to_group(
            UserPoolId=user_pool_id,
            Username=username,
            GroupName=group,
        )


def ensure_acm_certificate(domain_name: str) -> str:
    client = aws_client("acm")
    certificates = client.list_certificates()["CertificateSummaryList"]
    existing = next(
        (item for item in certificates if item["DomainName"] == domain_name),
        None,
    )
    if existing:
        return existing["CertificateArn"]
    return client.request_certificate(
        DomainName=domain_name,
        ValidationMethod="DNS",
        Tags=[{"Key": "Environment", "Value": "local-floci"}],
    )["CertificateArn"]


def ensure_ecr_repository(repository_name: str) -> dict:
    client = aws_client("ecr")

    try:
        response = client.describe_repositories(repositoryNames=[repository_name])
        return response["repositories"][0]

    except ClientError as error:
        error_code = error.response["Error"]["Code"]

        if error_code != "RepositoryNotFoundException":
            raise

    try:
        response = client.create_repository(
            repositoryName=repository_name,
            imageScanningConfiguration={
                "scanOnPush": True,
            },
            imageTagMutability="IMMUTABLE",
            tags=[
                {
                    "Key": "Environment",
                    "Value": "local-floci",
                }
            ],
        )
        return response["repository"]

    except ClientError as error:
        error_code = error.response["Error"]["Code"]

        # Another startup process may have created it
        # between describe and create.
        if error_code == "RepositoryAlreadyExistsException":
            response = client.describe_repositories(repositoryNames=[repository_name])
            return response["repositories"][0]

        raise


def portal_template_path() -> Path:
    configured = os.getenv("PORTAL_FLOCI_TEMPLATE_PATH")
    if configured:
        return Path(configured)
    return (
        Path(__file__).resolve().parents[1]
        / "infrastructure"
        / "cloudformation"
        / "portal.yaml"
    )


def portal_stack_parameters(
    certificate_arn: str, ecr_repository: dict
) -> list[dict[str, str]]:
    region = os.getenv("AWS_DEFAULT_REGION", "ap-southeast-1")
    account_id = os.getenv("FLOCI_DEFAULT_ACCOUNT_ID", "000000000000")
    return [
        {"ParameterKey": "Environment", "ParameterValue": "production"},
        {"ParameterKey": "DomainName", "ParameterValue": "portal.localhost"},
        {"ParameterKey": "CertificateArn", "ParameterValue": certificate_arn},
        {
            "ParameterKey": "SourceConnectionArn",
            "ParameterValue": (
                f"arn:aws:codestar-connections:{region}:{account_id}:"
                "connection/local-floci"
            ),
        },
        {
            "ParameterKey": "EcrRepositoryArn",
            "ParameterValue": ecr_repository["repositoryArn"],
        },
        {
            "ParameterKey": "EcrRepositoryUri",
            "ParameterValue": ecr_repository["repositoryUri"],
        },
        {
            "ParameterKey": "InitialImageUri",
            "ParameterValue": "public.ecr.aws/docker/library/nginx:alpine",
        },
        {
            "ParameterKey": "SafetyApiKey",
            "ParameterValue": "local-floci-safety-api-key",
        },
        {
            "ParameterKey": "EcsAmiId",
            "ParameterValue": "ami-amazonlinux2023",
        },
    ]


def ensure_portal_stack(certificate_arn: str, ecr_repository: dict) -> str:
    client = aws_client("cloudformation")
    stack_name = os.getenv(
        "PORTAL_FLOCI_STACK_NAME", "army-personnel-portal-local-full"
    )
    try:
        stack = client.describe_stacks(StackName=stack_name)["Stacks"][0]
        if stack["StackStatus"] == "CREATE_COMPLETE":
            return stack_name
        if stack["StackStatus"] == "ROLLBACK_COMPLETE":
            client.delete_stack(StackName=stack_name)
    except ClientError as error:
        stack_does_not_exist = error.response.get("Error", {}).get(
            "Code"
        ) == "ValidationError" and "does not exist" in str(error)
        if not missing_resource(error) and not stack_does_not_exist:
            raise

    template = portal_template_path().read_text(encoding="utf-8")
    local_resource_types = [
        (
            "EcsAutoScalingGroup",
            "AWS::AutoScaling::AutoScalingGroup",
            "AWS::Floci::AutoScalingGroupStub",
        ),
        (
            "Database",
            "AWS::RDS::DBInstance",
            "AWS::Floci::RdsDbInstanceStub",
        ),
        (
            "TaskDefinition",
            "AWS::ECS::TaskDefinition",
            "AWS::Floci::EcsTaskDefinitionStub",
        ),
        (
            "EcsService",
            "AWS::ECS::Service",
            "AWS::Floci::EcsServiceStub",
        ),
    ]
    for logical_id, production_type, local_type in local_resource_types:
        template = replace_resource_type(
            template, logical_id, production_type, local_type
        )

    client.create_stack(
        StackName=stack_name,
        TemplateBody=template,
        Parameters=portal_stack_parameters(certificate_arn, ecr_repository),
        Capabilities=["CAPABILITY_NAMED_IAM"],
    )
    for _ in range(120):
        stack = client.describe_stacks(StackName=stack_name)["Stacks"][0]
        status = stack["StackStatus"]
        if status == "CREATE_COMPLETE":
            return stack_name
        if status.endswith("FAILED") or "ROLLBACK" in status:
            raise RuntimeError(
                f"Floci stack {stack_name} failed: "
                f"{stack.get('StackStatusReason', status)}"
            )
        time.sleep(0.5)
    raise RuntimeError(f"Timed out creating Floci stack {stack_name}")


def stack_resource_id(stack_name: str, logical_id: str) -> str:
    resource = aws_client("cloudformation").describe_stack_resource(
        StackName=stack_name,
        LogicalResourceId=logical_id,
    )["StackResourceDetail"]
    return resource["PhysicalResourceId"]


def classify_stack_resource(resource: dict[str, object]) -> dict[str, object]:
    """Label a stack resource without treating Floci placeholders as real APIs."""
    logical_id = str(resource["LogicalResourceId"])
    resource_type = str(resource["ResourceType"])
    physical_id = str(resource.get("PhysicalResourceId", ""))
    transformed_stub = resource_type.startswith("AWS::Floci::")
    placeholder_match = SYNTHETIC_PHYSICAL_ID.fullmatch(physical_id)
    synthetic = transformed_stub or bool(
        placeholder_match
        and placeholder_match.group("logical_id") == logical_id
        and resource_type not in PROVIDER_BACKED_PLACEHOLDER_ID_TYPES
    )
    classification = "cloudformation-backed"
    detector = (
        "provider-backed-placeholder-id-exception"
        if resource_type in PROVIDER_BACKED_PLACEHOLDER_ID_TYPES
        else "provider-backed-physical-id"
    )
    handling = None
    acknowledged = True
    if synthetic:
        classification = "local-stub" if transformed_stub else "synthetic"
        detector = (
            "aws-floci-resource-type"
            if transformed_stub
            else "logical-id-placeholder-pattern"
        )
        handling = LOCAL_RESOURCE_HANDLING.get(
            logical_id, LOCAL_RESOURCE_TYPE_HANDLING.get(resource_type)
        )
        acknowledged = handling is not None
        if handling is None:
            handling = (
                "unsupported",
                "No project-specific substitute is registered; treat this as "
                "control-plane metadata only.",
            )
    return {
        "acknowledged": acknowledged,
        "classification": classification,
        "detector": detector,
        "handling": handling[0] if handling else "native-cloudformation-provider",
        "logical_id": logical_id,
        "physical_id": physical_id,
        "resource_type": resource_type,
        "status": str(resource.get("ResourceStatus", "UNKNOWN")),
        "summary": (
            handling[1] if handling else "Backed by a Floci CloudFormation provider."
        ),
    }


def collect_stack_inventory(stack_name: str) -> dict[str, object]:
    client = aws_client("cloudformation")
    resources: list[dict[str, object]] = []
    next_token = None
    while True:
        arguments = {"StackName": stack_name}
        if next_token:
            arguments["NextToken"] = next_token
        response = client.list_stack_resources(**arguments)
        resources.extend(
            classify_stack_resource(item)
            for item in response.get("StackResourceSummaries", [])
        )
        next_token = response.get("NextToken")
        if not next_token:
            break
    resources.sort(key=lambda item: str(item["logical_id"]))
    placeholders = [
        item
        for item in resources
        if item["classification"] in {"local-stub", "synthetic"}
    ]
    return {
        "detector": (
            "AWS::Floci::* local types and Floci's LogicalId-<8 hex> "
            "unsupported-resource physical ID convention, excluding known "
            "provider-backed EC2 route IDs"
        ),
        "placeholder_count": len(placeholders),
        "placeholders": placeholders,
        "stack_name": stack_name,
        "total_resource_count": len(resources),
        "unacknowledged_placeholder_count": sum(
            not bool(item["acknowledged"]) for item in placeholders
        ),
    }


def publish_stack_inventory(
    stack_name: str, bucket: str, key: str = INVENTORY_KEY
) -> dict[str, object]:
    inventory = collect_stack_inventory(stack_name)
    body = json.dumps(inventory, indent=2, sort_keys=True).encode("utf-8")
    aws_client("s3").put_object(
        Bucket=bucket,
        Key=key,
        Body=body,
        ContentType="application/json",
        Metadata={"floci-placeholder-inventory": "true"},
    )
    return {
        "bucket": bucket,
        "key": key,
        **inventory,
    }


def ensure_local_database(project: str, environment: str) -> dict[str, object]:
    username = "portal_admin"
    password = os.getenv(
        "PORTAL_FLOCI_DATABASE_PASSWORD", "local-floci-database-password"
    )
    secret_string = json.dumps(
        {"username": username, "password": password},
        separators=(",", ":"),
        sort_keys=True,
    )
    secret_arn = ensure_secret(
        aws_client("secretsmanager"),
        f"/{project}/{environment}/database",
        secret_string,
    )
    username_secret_arn = ensure_secret(
        aws_client("secretsmanager"),
        f"/{project}/{environment}/runtime/database-username",
        username,
    )
    password_secret_arn = ensure_secret(
        aws_client("secretsmanager"),
        f"/{project}/{environment}/runtime/database-password",
        password,
    )

    client = aws_client("rds")
    identifier = f"{project}-{environment}-runtime"
    try:
        instances = client.describe_db_instances(DBInstanceIdentifier=identifier).get(
            "DBInstances", []
        )
        instance = instances[0] if instances else None
    except ClientError as error:
        if not missing_resource(error):
            raise
        instance = None

    if instance is None:
        instance = client.create_db_instance(
            DBInstanceIdentifier=identifier,
            DBName="personnel",
            DBInstanceClass="db.t3.micro",
            Engine="postgres",
            EngineVersion="16",
            MasterUsername=username,
            MasterUserPassword=password,
            AllocatedStorage=20,
            Port=5432,
            PubliclyAccessible=False,
            Tags=[{"Key": "Environment", "Value": "local-floci"}],
        )["DBInstance"]

    for _ in range(240):
        instances = client.describe_db_instances(DBInstanceIdentifier=identifier).get(
            "DBInstances", []
        )
        if not instances:
            time.sleep(0.5)
            continue
        instance = instances[0]
        if instance["DBInstanceStatus"] == "available" and instance.get("Endpoint"):
            endpoint = instance["Endpoint"]
            return {
                "database_name": "personnel",
                "database_secret_arn": secret_arn,
                "host": os.getenv("PORTAL_FLOCI_DATABASE_HOST", "floci"),
                "identifier": identifier,
                "password_secret_arn": password_secret_arn,
                "port": endpoint["Port"],
                "username": username,
                "username_secret_arn": username_secret_arn,
            }
        if instance["DBInstanceStatus"] in {"failed", "incompatible-parameters"}:
            raise RuntimeError(
                f"Floci RDS instance {identifier} entered "
                f"{instance['DBInstanceStatus']}"
            )
        time.sleep(0.5)
    raise RuntimeError(f"Timed out waiting for Floci RDS instance {identifier}")


def ensure_runtime_task_definition(
    stack_name: str,
    project: str,
    environment: str,
    database: dict[str, object],
    application_secret_arn: str,
    user_pool_id: str,
    client_id: str,
) -> str:
    client = aws_client("ecs")
    family = f"{project}-{environment}-runtime"
    portal_port = int(os.getenv("PORTAL_FLOCI_PORT", "8080"))
    task = client.register_task_definition(
        family=family,
        taskRoleArn=iam_role_arn(stack_name, "TaskRole"),
        executionRoleArn=iam_role_arn(stack_name, "TaskExecutionRole"),
        networkMode="bridge",
        requiresCompatibilities=["EC2"],
        containerDefinitions=[
            {
                "name": "web",
                "image": os.getenv("PORTAL_FLOCI_IMAGE", "army-personnel-portal:floci"),
                "essential": True,
                "portMappings": [
                    {
                        "containerPort": 8080,
                        "hostPort": portal_port,
                        "protocol": "tcp",
                    }
                ],
                "environment": [
                    {"name": "AWS_REGION", "value": os.getenv("AWS_DEFAULT_REGION")},
                    {"name": "AWS_ENDPOINT_URL", "value": "http://floci:4566"},
                    {"name": "AWS_ACCESS_KEY_ID", "value": "testing"},
                    {"name": "AWS_SECRET_ACCESS_KEY", "value": "testing"},
                    {"name": "PORTAL_ENVIRONMENT", "value": environment},
                    {"name": "DATABASE_HOST", "value": str(database["host"])},
                    {"name": "DATABASE_PORT", "value": str(database["port"])},
                    {
                        "name": "DATABASE_NAME",
                        "value": str(database["database_name"]),
                    },
                    {"name": "DATABASE_SSLMODE", "value": "disable"},
                    {
                        "name": "EXPECTED_ALB_ARN",
                        "value": stack_resource_id(
                            stack_name, "ApplicationLoadBalancer"
                        ),
                    },
                    {
                        "name": "ALB_PUBLIC_KEY_URL_TEMPLATE",
                        "value": ("http://portal-auth:8081/local-auth/keys/{key_id}"),
                    },
                    {"name": "COGNITO_CLIENT_ID", "value": client_id},
                    {"name": "COGNITO_USER_POOL_ID", "value": user_pool_id},
                    {
                        "name": "ADMIN_PIPELINE_NAME",
                        "value": f"{project}-production",
                    },
                    {
                        "name": "ADMIN_ECS_CLUSTER",
                        "value": stack_resource_id(stack_name, "EcsCluster"),
                    },
                    {
                        "name": "ADMIN_ECS_SERVICE",
                        "value": f"{project}-{environment}-runtime",
                    },
                    {
                        "name": "ADMIN_AUTO_SCALING_GROUP",
                        "value": f"{project}-local-capacity",
                    },
                    {
                        "name": "ADMIN_DATABASE_IDENTIFIER",
                        "value": str(database["identifier"]),
                    },
                    {
                        "name": "ADMIN_ALARM_PREFIX",
                        "value": f"{project}-",
                    },
                    {
                        "name": "ADMIN_CLOUDTRAIL_NAME",
                        "value": f"{project}-local-audit",
                    },
                    {
                        "name": "ADMIN_SNAPSHOT_MODE",
                        "value": "floci-evidence",
                    },
                    {
                        "name": "ADMIN_RECOVERY_BUCKET",
                        "value": stack_resource_id(stack_name, "ArtifactBucket"),
                    },
                    {
                        "name": "COGNITO_ISSUER_URL",
                        "value": f"http://localhost:4566/{user_pool_id}",
                    },
                    {
                        "name": "COGNITO_JWKS_URL",
                        "value": (
                            f"http://floci:4566/{user_pool_id}/" ".well-known/jwks.json"
                        ),
                    },
                    {
                        "name": "DEMO_AUTH_ENABLED",
                        "value": os.getenv("PORTAL_FLOCI_DEMO_AUTH_ENABLED", "false"),
                    },
                    {"name": "SEED_DEMO_DATA", "value": "true"},
                ],
                "secrets": [
                    {
                        "name": "DATABASE_USERNAME",
                        "valueFrom": database["username_secret_arn"],
                    },
                    {
                        "name": "DATABASE_PASSWORD",
                        "valueFrom": database["password_secret_arn"],
                    },
                    {
                        "name": "FLASK_SECRET_KEY",
                        "valueFrom": application_secret_arn,
                    },
                ],
                "healthCheck": {
                    "command": [
                        "CMD-SHELL",
                        (
                            'python -c "import urllib.request; '
                            "urllib.request.urlopen('http://127.0.0.1:8080/health',"
                            'timeout=3)"'
                        ),
                    ],
                    "interval": 10,
                    "timeout": 5,
                    "retries": 6,
                    "startPeriod": 20,
                },
            }
        ],
        tags=[{"key": "Environment", "value": "local-floci"}],
    )["taskDefinition"]
    return task["taskDefinitionArn"]


def ensure_runtime_service(
    stack_name: str,
    project: str,
    environment: str,
    task_definition_arn: str,
) -> dict[str, str]:
    client = aws_client("ecs")
    cluster = stack_resource_id(stack_name, "EcsCluster")
    service_name = f"{project}-{environment}-runtime"
    response = client.describe_services(cluster=cluster, services=[service_name])
    services = response.get("services", [])
    if services:
        service = services[0]
        if service.get("desiredCount") != 1:
            client.update_service(
                cluster=cluster,
                service=service_name,
                desiredCount=1,
                taskDefinition=task_definition_arn,
            )
    else:
        service = client.create_service(
            cluster=cluster,
            serviceName=service_name,
            taskDefinition=task_definition_arn,
            desiredCount=1,
            launchType="EC2",
            deploymentController={"type": "EXTERNAL"},
            enableECSManagedTags=True,
            propagateTags="SERVICE",
            tags=[{"key": "Environment", "value": "local-floci"}],
        )["service"]

    for _ in range(240):
        service = client.describe_services(cluster=cluster, services=[service_name])[
            "services"
        ][0]
        if service["runningCount"] >= 1 and service["pendingCount"] == 0:
            time.sleep(2)
            stable = client.describe_services(cluster=cluster, services=[service_name])[
                "services"
            ][0]
            if stable["runningCount"] >= 1 and stable["pendingCount"] == 0:
                return {
                    "cluster": cluster,
                    "endpoint": (
                        f"http://127.0.0.1:{os.getenv('PORTAL_FLOCI_PORT', '8080')}"
                    ),
                    "service": service_name,
                    "task_definition": task_definition_arn,
                }
        time.sleep(0.5)
    events = service.get("events", [])
    raise RuntimeError(
        f"Timed out waiting for Floci ECS service {service_name}: {events[:3]}"
    )


def ensure_scaling_probe(stack_name: str, project: str) -> dict[str, str]:
    client = aws_client("ecs")
    cluster = stack_resource_id(stack_name, "EcsCluster")
    family = f"{project}-local-scaling-probe"
    task_definition = client.register_task_definition(
        family=family,
        networkMode="bridge",
        requiresCompatibilities=["EC2"],
        containerDefinitions=[
            {
                "name": "probe",
                "image": os.getenv(
                    "PORTAL_FLOCI_BUILD_IMAGE",
                    "army-personnel-portal:floci-build",
                ),
                "essential": True,
                "command": [
                    "sh",
                    "-c",
                    "while true; do sleep 3600; done",
                ],
            }
        ],
        tags=[{"key": "Purpose", "value": "local-scaling-substitute"}],
    )["taskDefinition"]["taskDefinitionArn"]
    service_name = f"{project}-local-scaling-probe"
    services = client.describe_services(cluster=cluster, services=[service_name]).get(
        "services", []
    )
    if not services:
        client.create_service(
            cluster=cluster,
            serviceName=service_name,
            taskDefinition=task_definition,
            desiredCount=1,
            launchType="EC2",
            deploymentController={"type": "ECS"},
            tags=[{"key": "Purpose", "value": "local-scaling-substitute"}],
        )
    elif services[0].get("desiredCount") != 1:
        client.update_service(
            cluster=cluster,
            service=service_name,
            desiredCount=1,
            taskDefinition=task_definition,
        )
    wait_for_service = None
    for _ in range(180):
        wait_for_service = client.describe_services(
            cluster=cluster, services=[service_name]
        )["services"][0]
        if (
            wait_for_service["runningCount"] == 1
            and wait_for_service["pendingCount"] == 0
        ):
            break
        time.sleep(0.5)
    else:
        raise RuntimeError(
            f"Scaling probe did not stabilize: "
            f"{wait_for_service.get('events', [])[:3]}"
        )

    alarm_name = f"{project}-local-scaling-high-cpu"
    aws_client("cloudwatch").put_metric_alarm(
        AlarmName=alarm_name,
        AlarmDescription=(
            "Drives the explicit local ECS scaling substitute; Floci does not "
            "implement Application Auto Scaling"
        ),
        Namespace="AWS/ECS",
        MetricName="CPUUtilization",
        Dimensions=[
            {"Name": "ClusterName", "Value": cluster},
            {"Name": "ServiceName", "Value": service_name},
        ],
        Statistic="Average",
        Period=60,
        EvaluationPeriods=1,
        DatapointsToAlarm=1,
        Threshold=60,
        ComparisonOperator="GreaterThanThreshold",
        TreatMissingData="notBreaching",
    )
    return {
        "alarm": alarm_name,
        "cluster": cluster,
        "service": service_name,
        "task_definition": task_definition,
    }


def ensure_cloudtrail(stack_name: str, project: str) -> str:
    client = aws_client("cloudtrail")
    trail_name = f"{project}-local-audit"
    trails = client.describe_trails(includeShadowTrails=False)["trailList"]
    trail = next((item for item in trails if item["Name"] == trail_name), None)
    if trail is None:
        trail = client.create_trail(
            Name=trail_name,
            S3BucketName=stack_resource_id(stack_name, "AuditBucket"),
            IncludeGlobalServiceEvents=True,
            IsMultiRegionTrail=True,
            EnableLogFileValidation=True,
        )
    client.start_logging(Name=trail_name)
    return trail["TrailARN"]


def ensure_http_subscription(topic_arn: str, endpoint: str) -> str:
    client = aws_client("sns")
    existing = next(
        (
            item
            for item in client.list_subscriptions_by_topic(TopicArn=topic_arn)[
                "Subscriptions"
            ]
            if item["Protocol"] == "http" and item["Endpoint"] == endpoint
        ),
        None,
    )
    if existing and existing["SubscriptionArn"] != "PendingConfirmation":
        return existing["SubscriptionArn"]
    client.subscribe(
        TopicArn=topic_arn,
        Protocol="http",
        Endpoint=endpoint,
        ReturnSubscriptionArn=True,
    )
    for _ in range(40):
        subscriptions = client.list_subscriptions_by_topic(TopicArn=topic_arn)[
            "Subscriptions"
        ]
        subscription = next(
            (
                item
                for item in subscriptions
                if item["Protocol"] == "http" and item["Endpoint"] == endpoint
            ),
            None,
        )
        if subscription and subscription["SubscriptionArn"] != "PendingConfirmation":
            return subscription["SubscriptionArn"]
        time.sleep(0.25)
    raise RuntimeError(f"SNS HTTP subscription was not confirmed: {endpoint}")


def ensure_operations_integrations(
    project: str,
    approval_topic_arn: str,
    alarm_topic_arn: str,
) -> dict[str, object]:
    sns = aws_client("sns")
    audit_topic_arn = sns.create_topic(Name=f"{project}-local-pipeline-audit")[
        "TopicArn"
    ]
    endpoints = {
        "alarms": "http://portal-ops:8082/sns/alarms",
        "approvals": "http://portal-ops:8082/sns/approvals",
        "audit": "http://portal-ops:8082/sns/audit",
    }
    subscriptions = {
        "alarms": ensure_http_subscription(alarm_topic_arn, endpoints["alarms"]),
        "approvals": ensure_http_subscription(
            approval_topic_arn, endpoints["approvals"]
        ),
        "audit": ensure_http_subscription(audit_topic_arn, endpoints["audit"]),
    }
    events = aws_client("events")
    rule_name = f"{project}-local-pipeline-audit"
    rule_arn = events.put_rule(
        Name=rule_name,
        Description=(
            "Collect explicit local pipeline events because Floci CodePipeline "
            "does not emit AWS service events"
        ),
        EventPattern=json.dumps({"source": ["local.codepipeline"]}),
        State="ENABLED",
    )["RuleArn"]
    failures = events.put_targets(
        Rule=rule_name,
        Targets=[{"Id": "LocalAuditTopic", "Arn": audit_topic_arn}],
    )["FailedEntryCount"]
    if failures:
        raise RuntimeError("Could not attach the local pipeline audit target")
    return {
        "audit_topic_arn": audit_topic_arn,
        "endpoints": endpoints,
        "event_rule_arn": rule_arn,
        "subscriptions": subscriptions,
    }


def iam_role_arn(stack_name: str, logical_id: str) -> str:
    role_name = stack_resource_id(stack_name, logical_id)
    return aws_client("iam").get_role(RoleName=role_name)["Role"]["Arn"]


def source_root() -> Path:
    configured = os.getenv("PORTAL_FLOCI_SOURCE_PATH")
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[1]


def create_source_archive() -> bytes:
    root = source_root()
    directory_names = [
        ".github",
        "buildspecs",
        "features",
        "infrastructure",
        "portal",
        "scripts",
        "tests",
    ]
    file_names = [
        ".flake8",
        "appspec.yaml",
        "Dockerfile",
        "Dockerfile.floci-build",
        "pyproject.toml",
        "requirements-dev.txt",
        "requirements.txt",
        "uv.lock",
    ]
    archive_buffer = BytesIO()
    with ZipFile(archive_buffer, "w", compression=ZIP_DEFLATED) as archive:
        for directory_name in directory_names:
            directory = root / directory_name
            if not directory.is_dir():
                raise RuntimeError(f"Local pipeline source is missing {directory}")
            for path in sorted(directory.rglob("*")):
                if path.is_file() and "__pycache__" not in path.parts:
                    archive.write(path, path.relative_to(root).as_posix())
        for file_name in file_names:
            path = root / file_name
            if not path.is_file():
                raise RuntimeError(f"Local pipeline source is missing {path}")
            archive.write(path, file_name)
    return archive_buffer.getvalue()


def ensure_pipeline_source(stack_name: str) -> tuple[str, str]:
    bucket = stack_resource_id(stack_name, "ArtifactBucket")
    key = "local/source.zip"
    aws_client("s3").put_object(
        Bucket=bucket,
        Key=key,
        Body=create_source_archive(),
        ContentType="application/zip",
        Metadata={"purpose": "floci-local-codepipeline-source"},
    )
    return bucket, key


def buildspec_contents(relative_path: str) -> str:
    path = source_root() / relative_path
    if not path.is_file():
        raise RuntimeError(f"Local CodeBuild buildspec was not found: {path}")
    return path.read_text(encoding="utf-8")


def environment_variables(values: dict[str, str]) -> list[dict[str, str]]:
    return [
        {"name": name, "value": value, "type": "PLAINTEXT"}
        for name, value in values.items()
    ]


def ensure_codebuild_projects(
    stack_name: str,
    project: str,
    source_bucket: str,
    source_key: str,
    codedeploy_application: str,
    codedeploy_group: str,
    ecs_cluster: str,
    ecs_service: str,
    approval_topic_arn: str,
    alarm_topic_arn: str,
    audit_bucket: str,
    scaling_probe: dict[str, str],
    ecr_repository_uri: str,
) -> dict[str, str]:
    client = aws_client("codebuild")
    existing = set(client.list_projects()["projects"])
    service_role = iam_role_arn(stack_name, "CodeBuildRole")
    build_image = os.getenv(
        "PORTAL_FLOCI_BUILD_IMAGE", "army-personnel-portal:floci-build"
    )
    portal_port = os.getenv("PORTAL_FLOCI_PORT", "8080")
    common_environment = {
        "AWS_ENDPOINT_URL": "http://floci:4566",
        "FLOCI_AUTH_GATEWAY_URL": "http://portal-auth:8081",
        "FLOCI_ENDPOINT_URL": "http://floci:4566",
        "FLOCI_LOCAL_PIPELINE": "true",
        "FLOCI_OPERATIONS_URL": "http://portal-ops:8082",
        "FLOCI_PORTAL_URL": f"http://host.docker.internal:{portal_port}",
        "ECR_REPOSITORY_URI": ecr_repository_uri,
        "ECR_REPOSITORY_NAME": project,
        "DOCKER_HOST": "tcp://floci-docker-proxy:2375",
        "PYTHONPATH": "/codebuild/output/src/src",
    }
    projects = {
        "build": {
            "buildspec": "buildspecs/build.yml",
            "description": "Format, lint, test, and package the local portal source",
            "privileged": True,
        },
        "security": {
            "buildspec": "buildspecs/security.yml",
            "description": "Run the portal SAST and dependency integrity gates",
            "privileged": False,
        },
        "integration": {
            "buildspec": "buildspecs/integration.yml",
            "description": "Run BDD and live Floci integration contracts",
            "privileged": True,
        },
        "notify": {
            "buildspec": "buildspecs/floci-notify.yml",
            "description": "Publish the local approval notification and audit event",
            "privileged": False,
        },
        "deploy": {
            "buildspec": "buildspecs/floci-deploy.yml",
            "description": (
                "Adapt pipeline artifacts to Floci AppSpecContent deployment"
            ),
            "privileged": False,
        },
        "verify": {
            "buildspec": "buildspecs/post-deploy.yml",
            "description": "Verify deployment task sets and live portal health",
            "privileged": False,
        },
    }
    deploy_environment = {
        "CODEDEPLOY_APPLICATION": codedeploy_application,
        "CODEDEPLOY_GROUP": codedeploy_group,
        "ECS_CLUSTER": ecs_cluster,
        "ECS_SERVICE": ecs_service,
    }
    operations_environment = {
        "ALARM_TOPIC_ARN": alarm_topic_arn,
        "APPROVAL_TOPIC_ARN": approval_topic_arn,
        "AUDIT_BUCKET": audit_bucket,
        "CLOUDTRAIL_NAME": f"{project}-local-audit",
        "CODEPIPELINE_NAME": f"{project}-production",
        "SCALING_ALARM_NAME": scaling_probe["alarm"],
        "SCALING_PROBE_SERVICE": scaling_probe["service"],
    }
    names: dict[str, str] = {}
    for purpose, configuration in projects.items():
        name = f"{project}-{purpose}"
        names[purpose] = name
        project_environment = dict(common_environment)
        if purpose in {"build", "deploy", "verify"}:
            project_environment.update(deploy_environment)
        if purpose in {"notify", "verify"}:
            project_environment.update(operations_environment)
            project_environment["ECS_CLUSTER"] = scaling_probe["cluster"]
        if purpose == "verify":
            project_environment.update(
                {
                    "AUTH_GATEWAY_HEALTH_URL": (
                        "http://portal-auth:8081/local-auth/health"
                    ),
                    "PORTAL_HEALTH_URL": (
                        f"http://host.docker.internal:{portal_port}/health"
                    ),
                }
            )
        arguments = dict(
            name=name,
            description=str(configuration["description"]),
            source={
                "type": "S3",
                "location": f"{source_bucket}/{source_key}",
                "buildspec": buildspec_contents(str(configuration["buildspec"])),
            },
            artifacts={
                "type": "S3",
                "location": f"{source_bucket}/local/codebuild/{purpose}",
                "packaging": "ZIP",
            },
            environment={
                "type": "LINUX_CONTAINER",
                "computeType": "BUILD_GENERAL1_SMALL",
                "image": build_image,
                "privilegedMode": bool(configuration["privileged"]),
                "environmentVariables": environment_variables(project_environment),
            },
            serviceRole=service_role,
        )
        if name in existing:
            client.update_project(**arguments)
        else:
            client.create_project(
                **arguments,
                tags=[{"key": "Environment", "value": "local-floci"}],
            )
    return names


def ensure_codedeploy(
    stack_name: str,
    project: str,
    ecs_cluster: str | None = None,
    ecs_service: str | None = None,
) -> tuple[str, str]:
    client = aws_client("codedeploy")
    application_name = project
    deployment_group_name = f"{project}-production"
    if application_name not in client.list_applications()["applications"]:
        client.create_application(
            applicationName=application_name,
            computePlatform="ECS",
            tags=[{"Key": "Environment", "Value": "local-floci"}],
        )
    groups = client.list_deployment_groups(applicationName=application_name)[
        "deploymentGroups"
    ]
    if deployment_group_name not in groups:
        production_listener = stack_resource_id(stack_name, "ProductionListener")
        test_listener = stack_resource_id(stack_name, "TestListener")
        client.create_deployment_group(
            applicationName=application_name,
            deploymentGroupName=deployment_group_name,
            serviceRoleArn=iam_role_arn(stack_name, "CodeDeployRole"),
            deploymentConfigName="CodeDeployDefault.ECSAllAtOnce",
            ecsServices=[
                {
                    "serviceName": ecs_service or project,
                    "clusterName": ecs_cluster or f"{project}-production",
                }
            ],
            deploymentStyle={
                "deploymentType": "BLUE_GREEN",
                "deploymentOption": "WITH_TRAFFIC_CONTROL",
            },
            loadBalancerInfo={
                "targetGroupPairInfoList": [
                    {
                        "targetGroups": [
                            {"name": f"{project}-blue"},
                            {"name": f"{project}-green"},
                        ],
                        "prodTrafficRoute": {"listenerArns": [production_listener]},
                        "testTrafficRoute": {"listenerArns": [test_listener]},
                    }
                ]
            },
            autoRollbackConfiguration={
                "enabled": True,
                "events": ["DEPLOYMENT_FAILURE"],
            },
        )
    return application_name, deployment_group_name


def ensure_codepipeline(
    stack_name: str,
    project: str,
    build_projects: dict[str, str],
) -> str:
    client = aws_client("codepipeline")
    pipeline_name = f"{project}-production"
    artifact_bucket = stack_resource_id(stack_name, "ArtifactBucket")
    pipeline = {
        "name": pipeline_name,
        "roleArn": iam_role_arn(stack_name, "PipelineRole"),
        "artifactStore": {"type": "S3", "location": artifact_bucket},
        "stages": [
            {
                "name": "Source",
                "actions": [
                    {
                        "name": "Source",
                        "actionTypeId": {
                            "category": "Source",
                            "owner": "AWS",
                            "provider": "S3",
                            "version": "1",
                        },
                        "runOrder": 1,
                        "configuration": {
                            "S3Bucket": artifact_bucket,
                            "S3ObjectKey": "local/source.zip",
                            "PollForSourceChanges": "false",
                        },
                        "outputArtifacts": [{"name": "SourceOutput"}],
                        "inputArtifacts": [],
                    }
                ],
            },
            {
                "name": "Build",
                "actions": [
                    {
                        "name": "TestPackagePublish",
                        "actionTypeId": {
                            "category": "Build",
                            "owner": "AWS",
                            "provider": "CodeBuild",
                            "version": "1",
                        },
                        "runOrder": 1,
                        "configuration": {"ProjectName": build_projects["build"]},
                        "inputArtifacts": [{"name": "SourceOutput"}],
                        "outputArtifacts": [],
                    }
                ],
            },
            {
                "name": "SecurityScan",
                "actions": [
                    {
                        "name": "BanditAndDependencyCheck",
                        "actionTypeId": {
                            "category": "Build",
                            "owner": "AWS",
                            "provider": "CodeBuild",
                            "version": "1",
                        },
                        "runOrder": 1,
                        "configuration": {"ProjectName": build_projects["security"]},
                        "inputArtifacts": [{"name": "SourceOutput"}],
                        "outputArtifacts": [],
                    }
                ],
            },
            {
                "name": "IntegrationTest",
                "actions": [
                    {
                        "name": "FlociAndBdd",
                        "actionTypeId": {
                            "category": "Build",
                            "owner": "AWS",
                            "provider": "CodeBuild",
                            "version": "1",
                        },
                        "runOrder": 1,
                        "configuration": {"ProjectName": build_projects["integration"]},
                        "inputArtifacts": [{"name": "SourceOutput"}],
                        "outputArtifacts": [],
                    }
                ],
            },
            {
                "name": "Approval",
                "actions": [
                    {
                        "name": "NotifyAdministrator",
                        "actionTypeId": {
                            "category": "Build",
                            "owner": "AWS",
                            "provider": "CodeBuild",
                            "version": "1",
                        },
                        "runOrder": 1,
                        "configuration": {"ProjectName": build_projects["notify"]},
                        "inputArtifacts": [{"name": "SourceOutput"}],
                        "outputArtifacts": [],
                    },
                    {
                        "name": "AdministratorApproval",
                        "actionTypeId": {
                            "category": "Approval",
                            "owner": "AWS",
                            "provider": "Manual",
                            "version": "1",
                        },
                        "runOrder": 2,
                        "configuration": {},
                        "inputArtifacts": [],
                        "outputArtifacts": [],
                    },
                ],
            },
            {
                "name": "Deploy",
                "actions": [
                    {
                        "name": "BlueGreenLocalAdapter",
                        "actionTypeId": {
                            "category": "Build",
                            "owner": "AWS",
                            "provider": "CodeBuild",
                            "version": "1",
                        },
                        "runOrder": 1,
                        "configuration": {"ProjectName": build_projects["deploy"]},
                        "inputArtifacts": [{"name": "SourceOutput"}],
                        "outputArtifacts": [],
                    }
                ],
            },
            {
                "name": "Verify",
                "actions": [
                    {
                        "name": "HealthAndTaskSets",
                        "actionTypeId": {
                            "category": "Build",
                            "owner": "AWS",
                            "provider": "CodeBuild",
                            "version": "1",
                        },
                        "runOrder": 1,
                        "configuration": {"ProjectName": build_projects["verify"]},
                        "inputArtifacts": [{"name": "SourceOutput"}],
                        "outputArtifacts": [],
                    }
                ],
            },
        ],
        "version": 1,
    }
    exists = any(
        item["name"] == pipeline_name for item in client.list_pipelines()["pipelines"]
    )
    if exists:
        client.update_pipeline(pipeline=pipeline)
    else:
        client.create_pipeline(
            pipeline=pipeline,
            tags=[{"key": "Environment", "value": "local-floci"}],
        )
    return pipeline_name


def ensure_auto_scaling(stack_name: str, project: str) -> str:
    client = aws_client("autoscaling")
    launch_configuration_name = f"{project}-local"
    configurations = client.describe_launch_configurations(
        LaunchConfigurationNames=[launch_configuration_name]
    )["LaunchConfigurations"]
    if not configurations:
        client.create_launch_configuration(
            LaunchConfigurationName=launch_configuration_name,
            ImageId="ami-amazonlinux2023",
            InstanceType="t3.small",
        )
    group_name = f"{project}-local-capacity"
    groups = client.describe_auto_scaling_groups(AutoScalingGroupNames=[group_name])[
        "AutoScalingGroups"
    ]
    if not groups:
        subnet_ids = [
            stack_resource_id(stack_name, "AppSubnetA"),
            stack_resource_id(stack_name, "AppSubnetB"),
        ]
        client.create_auto_scaling_group(
            AutoScalingGroupName=group_name,
            LaunchConfigurationName=launch_configuration_name,
            MinSize=2,
            MaxSize=4,
            DesiredCapacity=2,
            VPCZoneIdentifier=",".join(subnet_ids),
            Tags=[
                {
                    "Key": "Environment",
                    "Value": "local-floci",
                    "PropagateAtLaunch": True,
                }
            ],
        )
    return group_name


def configure_production_control_plane(
    project: str,
    environment: str,
    application_secret_arn: str,
    user_pool_id: str,
    client_id: str,
    approval_topic_arn: str,
    alarm_topic_arn: str,
) -> dict[str, object]:
    aws_client("ssm").put_parameter(
        Name=(
            "/aws/service/ecs/optimized-ami/amazon-linux-2023/" "recommended/image_id"
        ),
        Type="String",
        Value="ami-amazonlinux2023",
        Overwrite=True,
    )
    certificate_arn = ensure_acm_certificate("portal.localhost")
    repository = ensure_ecr_repository(project)
    stack_name = ensure_portal_stack(certificate_arn, repository)
    runtime: dict[str, str] = {}
    database: dict[str, object] = {}
    if os.getenv("PORTAL_FLOCI_RUNTIME_ENABLED", "true").lower() == "true":
        database = ensure_local_database(project, environment)
        task_definition_arn = ensure_runtime_task_definition(
            stack_name,
            project,
            environment,
            database,
            application_secret_arn,
            user_pool_id,
            client_id,
        )
        runtime = ensure_runtime_service(
            stack_name,
            project,
            environment,
            task_definition_arn,
        )
    scaling_probe = ensure_scaling_probe(stack_name, project)
    trail_arn = ensure_cloudtrail(stack_name, project)
    operations = ensure_operations_integrations(
        project,
        approval_topic_arn,
        alarm_topic_arn,
    )
    application_name, deployment_group_name = ensure_codedeploy(
        stack_name,
        project,
        runtime.get("cluster"),
        runtime.get("service"),
    )
    source_bucket, source_key = ensure_pipeline_source(stack_name)
    audit_bucket = stack_resource_id(stack_name, "AuditBucket")
    build_projects = ensure_codebuild_projects(
        stack_name,
        project,
        source_bucket,
        source_key,
        application_name,
        deployment_group_name,
        str(runtime.get("cluster", "")),
        str(runtime.get("service", "")),
        approval_topic_arn,
        alarm_topic_arn,
        audit_bucket,
        scaling_probe,
        repository["repositoryUri"],
    )
    pipeline_name = ensure_codepipeline(
        stack_name,
        project,
        build_projects,
    )
    auto_scaling_group = ensure_auto_scaling(stack_name, project)
    inventory = publish_stack_inventory(stack_name, source_bucket)
    return {
        "acm_certificate_arn": certificate_arn,
        "auto_scaling_group": auto_scaling_group,
        "cloudformation_stack": stack_name,
        "cloudtrail_arn": trail_arn,
        "codebuild_projects": list(build_projects.values()),
        "codedeploy_application": application_name,
        "codedeploy_group": deployment_group_name,
        "codepipeline": pipeline_name,
        "database": database.get("identifier"),
        "ecr_repository": repository["repositoryName"],
        "floci_resource_inventory": inventory,
        "operations": operations,
        "runtime": runtime,
        "scaling_probe": scaling_probe,
    }


def configure_portal_resources() -> dict[str, object]:
    region = os.getenv("AWS_DEFAULT_REGION", "ap-southeast-1")
    project = os.getenv("PORTAL_FLOCI_PROJECT_NAME", "army-personnel-portal")
    environment = os.getenv("PORTAL_FLOCI_ENVIRONMENT", "local")
    resource_prefix = f"{project}-{environment}"
    pool_suffix = "".join(
        character for character in resource_prefix if character.isalnum()
    )[:40]
    user_pool_id = os.getenv(
        "PORTAL_FLOCI_COGNITO_USER_POOL_ID",
        f"{region}_{pool_suffix or 'portal'}",
    )
    client_name = f"{resource_prefix}-client"
    secret_id = f"/{project}/{environment}/application"
    flask_secret_key = os.getenv(
        "PORTAL_FLOCI_SECRET_KEY",
        "local-floci-session-key-not-for-production",
    )

    secret_value = json.dumps(
        {
            "purpose": "flask-session",
            "secret_key": flask_secret_key,
        },
        separators=(",", ":"),
        sort_keys=True,
    )
    application_secret_arn = ensure_secret(
        aws_client("secretsmanager"), secret_id, secret_value
    )
    runtime_application_secret_arn = ensure_secret(
        aws_client("secretsmanager"),
        f"/{project}/{environment}/runtime/application-secret",
        flask_secret_key,
    )

    sns = aws_client("sns")
    approval_topic_arn = sns.create_topic(Name=f"{resource_prefix}-approvals")[
        "TopicArn"
    ]
    alarm_topic_arn = sns.create_topic(Name=f"{resource_prefix}-alarms")["TopicArn"]

    cognito = aws_client("cognito-idp")
    try:
        cognito.describe_user_pool(UserPoolId=user_pool_id)
    except ClientError as error:
        if not missing_resource(error):
            raise
        cognito.create_user_pool(
            PoolName=resource_prefix,
            Schema=[
                {
                    "Name": "service_number",
                    "AttributeDataType": "String",
                    "Mutable": True,
                    "Required": False,
                    "StringAttributeConstraints": {
                        "MinLength": "5",
                        "MaxLength": "32",
                    },
                }
            ],
            UserPoolTags={
                "floci:override-id": user_pool_id,
                "floci:override-cognito-client-id": "use-name",
                "floci:override-cognito-client-secret": (
                    os.getenv(
                        "PORTAL_FLOCI_COGNITO_CLIENT_SECRET",
                        "local-floci-client-secret-not-for-production",
                    )
                ),
            },
        )

    ensure_group(
        cognito,
        user_pool_id,
        "User",
        "Active-duty personnel self-service access",
        20,
    )
    ensure_group(
        cognito,
        user_pool_id,
        "Officer",
        "Leave approval authority",
        10,
    )
    ensure_group(
        cognito,
        user_pool_id,
        "Administrator",
        "Scoped architecture management authority",
        0,
    )

    clients = cognito.list_user_pool_clients(UserPoolId=user_pool_id, MaxResults=60)[
        "UserPoolClients"
    ]
    app_client = next(
        (item for item in clients if item["ClientName"] == client_name), None
    )
    if app_client is None:
        app_client = cognito.create_user_pool_client(
            UserPoolId=user_pool_id,
            ClientName=client_name,
            GenerateSecret=True,
        )["UserPoolClient"]

    local_users = [
        {
            "display_name": "3SG Alex Tan",
            "group": "User",
            "password": os.getenv("PORTAL_FLOCI_USER_PASSWORD", "LocalUser123!"),
            "service_number": "S1234567A",
            "username": "alex@example.test",
        },
        {
            "display_name": "CPT Maya Lim",
            "group": "Officer",
            "password": os.getenv("PORTAL_FLOCI_OFFICER_PASSWORD", "LocalOfficer123!"),
            "service_number": "O7654321B",
            "username": "maya@example.test",
        },
        {
            "display_name": "MAJ Sarah Chen",
            "group": "Administrator",
            "password": os.getenv(
                "PORTAL_FLOCI_ADMINISTRATOR_PASSWORD",
                "LocalAdministrator123!",
            ),
            "service_number": "A0000001A",
            "username": "admin@example.test",
        },
    ]
    for local_user in local_users:
        ensure_cognito_user(cognito, user_pool_id, **local_user)

    resources = {
        "alarm_topic_arn": alarm_topic_arn,
        "application_secret_arn": application_secret_arn,
        "application_secret_id": secret_id,
        "approval_topic_arn": approval_topic_arn,
        "bootstrap_mode": os.getenv("PORTAL_FLOCI_BOOTSTRAP_MODE", "full"),
        "cognito_client_id": app_client["ClientId"],
        "cognito_local_users": [
            {"role": item["group"], "username": item["username"]}
            for item in local_users
        ],
        "cognito_user_pool_id": user_pool_id,
    }
    if resources["bootstrap_mode"] == "full":
        resources.update(
            configure_production_control_plane(
                project,
                environment,
                runtime_application_secret_arn,
                user_pool_id,
                app_client["ClientId"],
                approval_topic_arn,
                alarm_topic_arn,
            )
        )
    return resources


if __name__ == "__main__":
    configured_resources = configure_portal_resources()
    ready_file = Path(
        os.getenv("PORTAL_FLOCI_READY_FILE", "/tmp/portal-ready")  # nosec B108
    )
    ready_file.write_text("ready\n", encoding="utf-8")
    print(json.dumps(configured_resources, indent=2, sort_keys=True))

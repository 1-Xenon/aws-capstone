from __future__ import annotations

from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).parents[2]
TEMPLATE = ROOT / "infrastructure" / "cloudformation" / "portal.yaml"
BOOTSTRAP_TEMPLATE = ROOT / "infrastructure" / "cloudformation" / "bootstrap.yaml"


class CloudFormationLoader(yaml.SafeLoader):
    pass


def intrinsic(loader, tag_suffix, node):
    if isinstance(node, yaml.ScalarNode):
        value = loader.construct_scalar(node)
    elif isinstance(node, yaml.SequenceNode):
        value = loader.construct_sequence(node)
    else:
        value = loader.construct_mapping(node)
    return {tag_suffix: value}


CloudFormationLoader.add_multi_constructor("!", intrinsic)


@pytest.fixture(scope="module")
def template():
    with TEMPLATE.open(encoding="utf-8") as stream:
        return yaml.load(stream, Loader=CloudFormationLoader)


@pytest.fixture(scope="module")
def resources(template):
    return template["Resources"]


def resources_of_type(resources, resource_type):
    return [
        resource
        for resource in resources.values()
        if resource.get("Type") == resource_type
    ]


def load_template(path):
    with path.open(encoding="utf-8") as stream:
        return yaml.load(stream, Loader=CloudFormationLoader)


@pytest.mark.integration
def test_network_has_two_az_three_tier_subnets_and_nacls(resources):
    assert len(resources_of_type(resources, "AWS::EC2::Subnet")) >= 6
    assert len(resources_of_type(resources, "AWS::EC2::NetworkAcl")) == 3
    assert len(resources_of_type(resources, "AWS::EC2::NatGateway")) == 2


@pytest.mark.integration
def test_private_app_nacl_allows_nat_https_return_traffic(resources):
    entries = resources_of_type(resources, "AWS::EC2::NetworkAclEntry")
    assert any(
        entry["Properties"].get("NetworkAclId") == {"Ref": "AppNetworkAcl"}
        and entry["Properties"].get("Egress", False) is False
        and entry["Properties"].get("Protocol") == 6
        and entry["Properties"].get("CidrBlock") == "0.0.0.0/0"
        and entry["Properties"].get("PortRange") == {"From": 1024, "To": 65535}
        for entry in entries
    )


@pytest.mark.integration
def test_public_nacl_allows_production_and_blue_green_test_listeners(resources):
    entries = resources_of_type(resources, "AWS::EC2::NetworkAclEntry")
    ingress_ports = {
        entry["Properties"]["PortRange"]["From"]
        for entry in entries
        if entry["Properties"].get("NetworkAclId") == {"Ref": "PublicNetworkAcl"}
        and entry["Properties"].get("Egress", False) is False
        and entry["Properties"].get("Protocol") == 6
        and entry["Properties"].get("CidrBlock") == "0.0.0.0/0"
        and entry["Properties"].get("PortRange", {}).get("From")
        == entry["Properties"].get("PortRange", {}).get("To")
    }
    assert {443, 8443} <= ingress_ports


@pytest.mark.integration
def test_ecs_capacity_is_backed_by_resilient_auto_scaling(resources):
    groups = resources_of_type(resources, "AWS::AutoScaling::AutoScalingGroup")
    assert len(groups) == 1
    assert int(groups[0]["Properties"]["MinSize"]) >= 2
    assert resources_of_type(resources, "AWS::ECS::CapacityProvider")
    service = resources_of_type(resources, "AWS::ECS::Service")[0]
    assert service["Properties"]["DeploymentController"]["Type"] == "CODE_DEPLOY"
    assert int(service["Properties"]["DesiredCount"]) >= 2


@pytest.mark.integration
def test_database_is_encrypted_private_and_multi_az(resources):
    database = resources_of_type(resources, "AWS::RDS::DBInstance")[0]["Properties"]
    assert database["MultiAZ"] is True
    assert database["StorageEncrypted"] is True
    assert database["DeletionProtection"] is True
    assert "MasterUserPassword" not in database
    assert resources_of_type(resources, "AWS::RDS::DBSubnetGroup")


@pytest.mark.integration
def test_monitoring_has_dashboard_and_three_required_alarms(resources):
    assert resources_of_type(resources, "AWS::CloudWatch::Dashboard")
    alarms = resources_of_type(resources, "AWS::CloudWatch::Alarm")
    metrics = {alarm["Properties"]["MetricName"] for alarm in alarms}
    assert {"CPUUtilization", "ErrorCount", "Latency"} <= metrics


@pytest.mark.integration
def test_pipeline_has_all_required_stages_in_order(resources):
    pipeline = resources_of_type(resources, "AWS::CodePipeline::Pipeline")[0]
    stages = [stage["Name"] for stage in pipeline["Properties"]["Stages"]]
    assert stages == [
        "Source",
        "Build",
        "SecurityScan",
        "IntegrationTest",
        "Approval",
        "Deploy",
        "Verify",
    ]
    approval = pipeline["Properties"]["Stages"][4]["Actions"][0]
    assert approval["ActionTypeId"]["Category"] == "Approval"
    assert approval["Name"] == "AdministratorApproval"
    assert "NotificationArn" in approval["Configuration"]


@pytest.mark.integration
def test_cognito_role_hierarchy_includes_scoped_administrator(resources):
    groups = {
        resource["Properties"]["GroupName"]: resource["Properties"]
        for resource in resources_of_type(resources, "AWS::Cognito::UserPoolGroup")
    }
    assert set(groups) == {"User", "Officer", "Administrator"}
    assert groups["Administrator"]["Precedence"] < groups["Officer"]["Precedence"]
    assert groups["Officer"]["Precedence"] < groups["User"]["Precedence"]
    assert "architecture" in groups["Administrator"]["Description"].lower()


@pytest.mark.integration
def test_administrator_control_permissions_are_explicit_and_resource_scoped(
    resources,
):
    policies = resources["TaskRole"]["Properties"]["Policies"]
    control = next(
        policy
        for policy in policies
        if policy["PolicyName"] == "AdministratorArchitectureControl"
    )
    statements = control["PolicyDocument"]["Statement"]
    actions = {
        action
        for statement in statements
        for action in (
            statement["Action"]
            if isinstance(statement["Action"], list)
            else [statement["Action"]]
        )
    }
    assert {
        "codepipeline:GetPipelineState",
        "codepipeline:StartPipelineExecution",
        "ecs:UpdateService",
        "rds:CreateDBSnapshot",
        "cognito-idp:ListGroups",
        "cloudwatch:DescribeAlarms",
        "cloudtrail:GetTrailStatus",
    } <= actions
    for statement in statements:
        statement_actions = (
            statement["Action"]
            if isinstance(statement["Action"], list)
            else [statement["Action"]]
        )
        if {
            "codepipeline:StartPipelineExecution",
            "ecs:UpdateService",
            "rds:CreateDBSnapshot",
        }.intersection(statement_actions):
            assert statement["Resource"] != "*"


@pytest.mark.integration
def test_pipeline_uses_codedeploy_ecs_blue_green(resources):
    assert resources_of_type(resources, "AWS::CodeDeploy::Application")
    assert resources_of_type(resources, "AWS::CodeDeploy::DeploymentGroup")
    pipeline = resources_of_type(resources, "AWS::CodePipeline::Pipeline")[0]
    deploy = pipeline["Properties"]["Stages"][5]["Actions"][0]
    assert deploy["ActionTypeId"]["Provider"] == "CodeDeployToECS"
    assert (
        len(resources_of_type(resources, "AWS::ElasticLoadBalancingV2::TargetGroup"))
        == 2
    )
    group = resources_of_type(resources, "AWS::CodeDeploy::DeploymentGroup")[0]
    ready = group["Properties"]["BlueGreenDeploymentConfiguration"][
        "DeploymentReadyOption"
    ]
    assert ready["ActionOnTimeout"] == "CONTINUE_DEPLOYMENT"
    assert "WaitTimeInMinutes" not in ready


@pytest.mark.integration
def test_artifacts_and_audit_logs_have_retention_controls(resources):
    buckets = resources_of_type(resources, "AWS::S3::Bucket")
    assert buckets
    assert all("LifecycleConfiguration" in bucket["Properties"] for bucket in buckets)
    assert resources_of_type(resources, "AWS::CloudTrail::Trail")


@pytest.mark.integration
def test_artifact_and_audit_buckets_deny_all_insecure_transport(resources):
    policies = {
        policy["Properties"]["Bucket"]["Ref"]: policy["Properties"]["PolicyDocument"]
        for policy in resources_of_type(resources, "AWS::S3::BucketPolicy")
        if isinstance(policy["Properties"].get("Bucket"), dict)
        and "Ref" in policy["Properties"]["Bucket"]
    }
    for bucket in ("ArtifactBucket", "AuditBucket"):
        assert bucket in policies
        tls_denies = [
            statement
            for statement in policies[bucket]["Statement"]
            if statement.get("Effect") == "Deny"
            and statement.get("Action") == "s3:*"
            and statement.get("Condition") == {"Bool": {"aws:SecureTransport": "false"}}
        ]
        assert len(tls_denies) == 1
        resources_in_deny = tls_denies[0]["Resource"]
        assert isinstance(resources_in_deny, list)
        assert len(resources_in_deny) == 2


@pytest.mark.integration
def test_no_iam_policy_grants_all_actions(resources):
    for resource in resources.values():
        if resource.get("Type") not in {"AWS::IAM::Role", "AWS::IAM::Policy"}:
            continue
        text = yaml.safe_dump(resource)
        assert "Action: '*'" not in text
        assert 'Action: "*"' not in text


@pytest.mark.integration
def test_ecr_and_passrole_permissions_are_resource_and_service_scoped(resources):
    instance_statements = resources["EcsInstanceRole"]["Properties"]["Policies"][0][
        "PolicyDocument"
    ]["Statement"]
    repository_actions = {
        "ecr:BatchCheckLayerAvailability",
        "ecr:GetDownloadUrlForLayer",
        "ecr:BatchGetImage",
    }
    matching = [
        statement
        for statement in instance_statements
        if repository_actions
        <= set(
            statement["Action"]
            if isinstance(statement["Action"], list)
            else [statement["Action"]]
        )
    ]
    assert len(matching) == 1
    assert matching[0]["Resource"] == {"Ref": "EcrRepositoryArn"}

    deploy_statements = resources["CodeDeployRole"]["Properties"]["Policies"][0][
        "PolicyDocument"
    ]["Statement"]
    pass_role = next(
        statement
        for statement in deploy_statements
        if statement["Action"] == "iam:PassRole"
    )
    assert pass_role["Condition"] == {
        "StringEquals": {"iam:PassedToService": "ecs-tasks.amazonaws.com"}
    }


@pytest.mark.integration
def test_buildspecs_cover_every_pipeline_quality_gate(resources):
    expected = {
        "build.yml": ("black --check", "flake8", "pytest", "cov-fail-under=80"),
        "security.yml": ("bandit", "safety", "severity-level high"),
        "integration.yml": (
            "pytest",
            "tests/integration",
            "tests/bdd",
            "floci/floci:1.5.33",
            "FLOCI_ENDPOINT_URL",
            "finally",
        ),
        "post-deploy.yml": ("verify-deployment.sh", "verify-alarms.sh"),
    }
    for filename, required in expected.items():
        contents = (ROOT / "buildspecs" / filename).read_text(encoding="utf-8")
        for marker in required:
            assert marker in contents

    build = (ROOT / "buildspecs" / "build.yml").read_text(encoding="utf-8")
    assert "ecr describe-images" in build
    assert "imageTag=${IMAGE_TAG}" in build
    assert "Reusing immutable image" in build

    integration = resources["IntegrationProject"]["Properties"]["Environment"]
    assert integration["PrivilegedMode"] is True


@pytest.mark.integration
def test_container_receives_database_secret_not_plaintext_password(resources):
    task = resources_of_type(resources, "AWS::ECS::TaskDefinition")[0]
    container = task["Properties"]["ContainerDefinitions"][0]
    names = {entry["Name"] for entry in container["Secrets"]}
    assert {"DATABASE_USERNAME", "DATABASE_PASSWORD"} <= names
    environment_names = {entry["Name"] for entry in container["Environment"]}
    assert "DATABASE_PASSWORD" not in environment_names


@pytest.mark.integration
def test_main_template_is_uploaded_for_cloudformation_size_limit():
    """The main template exceeds CloudFormation's 51,200-byte body limit."""
    bootstrap = load_template(BOOTSTRAP_TEMPLATE)
    deployment_buckets = resources_of_type(bootstrap["Resources"], "AWS::S3::Bucket")
    assert len(deployment_buckets) == 1
    bucket = deployment_buckets[0]["Properties"]
    assert bucket["BucketEncryption"]
    assert bucket["VersioningConfiguration"]["Status"] == "Enabled"
    assert bucket["PublicAccessBlockConfiguration"] == {
        "BlockPublicAcls": True,
        "BlockPublicPolicy": True,
        "IgnorePublicAcls": True,
        "RestrictPublicBuckets": True,
    }
    assert bucket["LifecycleConfiguration"]
    assert "TemplateBucketName" in bootstrap["Outputs"]

    deploy = (ROOT / "scripts" / "deploy.sh").read_text(encoding="utf-8")
    teardown = (ROOT / "scripts" / "teardown.sh").read_text(encoding="utf-8")
    assert (
        'deployment_bucket="$(output "$bootstrap_stack" TemplateBucketName)"' in deploy
    )
    assert '--s3-bucket "$deployment_bucket"' in deploy
    assert (
        'empty_versioned_bucket.py "$profile" "$region" "$deployment_bucket"'
        in teardown
    )
    assert teardown.count("s3api delete-bucket") >= 2
    assert '--bucket "$artifact_bucket"' in teardown
    assert '--bucket "$audit_bucket"' in teardown
    empty_helper = (ROOT / "scripts" / "empty_versioned_bucket.py").read_text(
        encoding="utf-8"
    )
    assert "target.delete()" not in empty_helper


@pytest.mark.integration
def test_deployment_runs_non_mutating_preflight_before_provisioning():
    deploy = (ROOT / "scripts" / "deploy.sh").read_text(encoding="utf-8")
    assert "AWS_ENDPOINT_URL" in deploy
    assert "scripts/preflight.sh" in deploy
    assert deploy.index("scripts/preflight.sh") < deploy.index(
        "aws cloudformation deploy"
    )

    preflight_path = ROOT / "scripts" / "preflight.sh"
    assert preflight_path.is_file()
    preflight = preflight_path.read_text(encoding="utf-8")
    assert "AWS_ENDPOINT_URL" in preflight
    for required in (
        "aws sts get-caller-identity",
        "scripts/verify-github.sh",
        "docker info",
        "cloudformation validate-template",
        "rds describe-orderable-db-instance-options",
        "deploy get-deployment-config",
        "cfn-lint",
    ):
        assert required in preflight
    for prohibited in (
        "cloudformation deploy",
        "cloudformation create-stack",
        "ecr create-repository",
        "deploy create-application",
    ):
        assert prohibited not in preflight


@pytest.mark.integration
def test_alb_can_reach_cognito_and_tasks_receive_verifier_identity(resources):
    alb = resources["AlbSecurityGroup"]["Properties"]
    assert any(
        rule.get("IpProtocol") == "tcp"
        and rule.get("FromPort") == 443
        and rule.get("ToPort") == 443
        and rule.get("CidrIp") == "0.0.0.0/0"
        for rule in alb["SecurityGroupEgress"]
    )

    task = resources["TaskDefinition"]["Properties"]["ContainerDefinitions"][0]
    environment_names = {item["Name"] for item in task["Environment"]}
    assert {
        "EXPECTED_ALB_ARN",
        "COGNITO_CLIENT_ID",
        "COGNITO_USER_POOL_ID",
        "COGNITO_LOGOUT_URL",
    } <= environment_names


@pytest.mark.integration
def test_pipeline_and_build_roles_cover_runtime_delivery_actions(resources):
    pipeline_policy = resources["PipelineRole"]["Properties"]["Policies"][0][
        "PolicyDocument"
    ]
    pipeline_actions = {
        action
        for statement in pipeline_policy["Statement"]
        for action in (
            statement["Action"]
            if isinstance(statement["Action"], list)
            else [statement["Action"]]
        )
    }
    assert "ecs:RegisterTaskDefinition" in pipeline_actions

    build_policy = resources["CodeBuildRole"]["Properties"]["Policies"][0][
        "PolicyDocument"
    ]
    build_actions = {
        action
        for statement in build_policy["Statement"]
        for action in (
            statement["Action"]
            if isinstance(statement["Action"], list)
            else [statement["Action"]]
        )
    }
    assert {
        "codebuild:CreateReportGroup",
        "codebuild:CreateReport",
        "codebuild:UpdateReport",
        "codebuild:BatchPutTestCases",
        "codebuild:BatchPutCodeCoverages",
    } <= build_actions

    deploy_policy = resources["CodeDeployRole"]["Properties"]["Policies"][0][
        "PolicyDocument"
    ]
    deploy_actions = {
        action
        for statement in deploy_policy["Statement"]
        for action in (
            statement["Action"]
            if isinstance(statement["Action"], list)
            else [statement["Action"]]
        )
    }
    assert {"s3:GetObject", "s3:GetObjectVersion"} <= deploy_actions


@pytest.mark.integration
def test_post_deploy_verifies_active_targets_and_database_health(resources):
    project = resources["VerificationProject"]["Properties"]
    variables = {
        item["Name"] for item in project["Environment"]["EnvironmentVariables"]
    }
    assert {
        "ECS_CLUSTER",
        "ECS_SERVICE",
        "PRODUCTION_LISTENER_ARN",
    } <= variables

    verifier = ROOT / "scripts" / "verify-deployment.sh"
    assert verifier.is_file()
    source = verifier.read_text(encoding="utf-8")
    for required in (
        "aws ecs wait services-stable",
        "aws ecs describe-services",
        "aws elbv2 describe-listeners",
        "aws elbv2 describe-target-health",
        "evidence/live/post-deploy",
    ):
        assert required in source

    policy = resources["CodeBuildRole"]["Properties"]["Policies"][0]["PolicyDocument"]
    actions = {
        action
        for statement in policy["Statement"]
        for action in (
            statement["Action"]
            if isinstance(statement["Action"], list)
            else [statement["Action"]]
        )
    }
    assert {
        "elasticloadbalancing:DescribeListeners",
        "elasticloadbalancing:DescribeTargetHealth",
    } <= actions

    alarm_verifier = (ROOT / "scripts" / "verify-alarms.sh").read_text(encoding="utf-8")
    assert "--state-value INSUFFICIENT_DATA" in alarm_verifier


@pytest.mark.integration
def test_live_evidence_captures_approval_subscription_and_blue_green():
    template = load_template(TEMPLATE)
    expected_outputs = {
        "EcsClusterName",
        "EcsServiceName",
        "ProductionListenerArn",
        "CodeDeployApplicationName",
        "CodeDeployDeploymentGroupName",
        "ApprovalTopicArn",
    }
    assert expected_outputs <= set(template["Outputs"])

    capture = (ROOT / "scripts" / "capture-evidence.sh").read_text(encoding="utf-8")
    for required in (
        "verify-deployment.sh",
        "deploy list-deployments",
        "deploy get-deployment",
        "cloudtrail lookup-events",
        "PutApprovalResult",
        "sns list-subscriptions-by-topic",
    ):
        assert required in capture
    validator = (ROOT / "scripts" / "validate_evidence.py").read_text(encoding="utf-8")
    assert "PendingConfirmation" in validator


@pytest.mark.integration
def test_live_evidence_proves_stack_dashboard_pipeline_audit_and_exact_approval():
    """Live capture must prove the rubric controls, not merely save nearby data."""
    template = load_template(TEMPLATE)
    assert {
        "DashboardName",
        "PipelineAuditLogGroupName",
    } <= set(template["Outputs"])

    capture = (ROOT / "scripts" / "capture-evidence.sh").read_text(encoding="utf-8")
    validator = (ROOT / "scripts" / "validate_evidence.py").read_text(encoding="utf-8")
    for required in (
        "cloudwatch get-dashboard",
        "logs filter-log-events",
        "codepipeline list-action-executions",
        "CREATE_COMPLETE",
        "UPDATE_COMPLETE",
    ):
        assert required in capture
    for required in ("AdministratorApproval", "Approved", "EXPECTED_ACTIONS"):
        assert required in validator


@pytest.mark.integration
def test_controlled_drift_is_redetected_as_in_sync_after_repair():
    drift = (ROOT / "scripts" / "drift-test.sh").read_text(encoding="utf-8")
    capture = (ROOT / "scripts" / "capture-evidence.sh").read_text(encoding="utf-8")
    assert "run_detection" in drift
    assert drift.count("run_detection ") >= 2
    for required in ("post-repair", "IN_SYNC"):
        assert required in drift
        assert required in capture


@pytest.mark.integration
def test_protected_quality_gate_builds_and_smoke_tests_production_container():
    workflow = (ROOT / ".github" / "workflows" / "quality.yml").read_text(
        encoding="utf-8"
    )
    assert "Verify production container" in workflow
    assert "scripts/verify-container.sh" in workflow

    verifier_path = ROOT / "scripts" / "verify-container.sh"
    assert verifier_path.is_file()
    verifier = verifier_path.read_text(encoding="utf-8")
    for required in (
        "docker build --pull",
        "docker image inspect",
        "docker run --detach",
        "docker inspect",
        "docker logs",
        "/health",
        "trap cleanup EXIT",
    ):
        assert required in verifier


@pytest.mark.integration
def test_zero_resource_preflight_uses_aws_to_validate_the_main_template():
    preflight = (ROOT / "scripts" / "preflight.sh").read_text(encoding="utf-8")
    assert "render_validation_template.py" in preflight
    assert "portal-validation" in preflight
    assert preflight.count("cloudformation validate-template") >= 2

    renderer = ROOT / "scripts" / "render_validation_template.py"
    assert renderer.is_file()
    source = renderer.read_text(encoding="utf-8")
    for required in ("51200", "cfnlint.decode", "Description"):
        assert required in source

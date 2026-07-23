from __future__ import annotations

from datetime import datetime, timezone
import json

import pytest
from botocore.exceptions import ClientError

from portal.services.architecture import (
    ArchitectureOperationError,
    ArchitectureService,
)


CONFIG = {
    "AWS_REGION": "ap-southeast-1",
    "COGNITO_USER_POOL_ID": "ap-southeast-1_portal",
    "ADMIN_PIPELINE_NAME": "portal-production",
    "ADMIN_ECS_CLUSTER": "portal-production",
    "ADMIN_ECS_SERVICE": "portal-production",
    "ADMIN_AUTO_SCALING_GROUP": "portal-production-capacity",
    "ADMIN_DATABASE_IDENTIFIER": "portal-production",
    "ADMIN_ALARM_PREFIX": "portal-production",
    "ADMIN_CLOUDTRAIL_NAME": "portal-production",
}


class FakeCognito:
    def list_groups(self, **request):
        assert request["UserPoolId"] == CONFIG["COGNITO_USER_POOL_ID"]
        return {
            "Groups": [
                {"GroupName": "User"},
                {"GroupName": "Officer"},
                {"GroupName": "Administrator"},
            ]
        }


class FakePipeline:
    def __init__(self):
        self.started = []

    def get_pipeline_state(self, **request):
        assert request["name"] == CONFIG["ADMIN_PIPELINE_NAME"]
        return {
            "stageStates": [
                {
                    "stageName": "Source",
                    "actionStates": [{"latestExecution": {"status": "Succeeded"}}],
                },
                {
                    "stageName": "Approval",
                    "actionStates": [{"latestExecution": {"status": "InProgress"}}],
                },
            ]
        }

    def start_pipeline_execution(self, **request):
        self.started.append(request)
        return {"pipelineExecutionId": "pipeline-execution-1"}


class FakeEcs:
    def __init__(self):
        self.updated = []

    def describe_services(self, **request):
        assert request == {
            "cluster": CONFIG["ADMIN_ECS_CLUSTER"],
            "services": [CONFIG["ADMIN_ECS_SERVICE"]],
        }
        return {
            "services": [
                {
                    "desiredCount": 2,
                    "runningCount": 2,
                    "pendingCount": 0,
                }
            ]
        }

    def update_service(self, **request):
        self.updated.append(request)
        return {"service": {"deployments": [{"id": "deployment-1"}]}}


class FakeAutoScaling:
    def describe_auto_scaling_groups(self, **request):
        assert request["AutoScalingGroupNames"] == [CONFIG["ADMIN_AUTO_SCALING_GROUP"]]
        return {
            "AutoScalingGroups": [{"MinSize": 2, "MaxSize": 4, "DesiredCapacity": 2}]
        }


class FakeRds:
    def __init__(self):
        self.snapshots = []

    def describe_db_instances(self, **request):
        assert request["DBInstanceIdentifier"] == CONFIG["ADMIN_DATABASE_IDENTIFIER"]
        return {
            "DBInstances": [
                {
                    "DBInstanceStatus": "available",
                    "MultiAZ": True,
                    "BackupRetentionPeriod": 7,
                }
            ]
        }

    def create_db_snapshot(self, **request):
        self.snapshots.append(request)
        return {"DBSnapshot": {"DBSnapshotIdentifier": request["DBSnapshotIdentifier"]}}


class FakeS3:
    def __init__(self):
        self.objects = []

    def put_object(self, **request):
        self.objects.append(request)
        return {}


class FakeCloudWatch:
    def describe_alarms(self, **request):
        assert request["AlarmNamePrefix"] == CONFIG["ADMIN_ALARM_PREFIX"]
        return {
            "MetricAlarms": [
                {"StateValue": "OK"},
                {"StateValue": "OK"},
                {"StateValue": "INSUFFICIENT_DATA"},
            ]
        }


class FakeCloudTrail:
    def get_trail_status(self, **request):
        assert request["Name"] == CONFIG["ADMIN_CLOUDTRAIL_NAME"]
        return {"IsLogging": True}


def fake_clients():
    return {
        "autoscaling": FakeAutoScaling(),
        "cloudtrail": FakeCloudTrail(),
        "cloudwatch": FakeCloudWatch(),
        "codepipeline": FakePipeline(),
        "cognito-idp": FakeCognito(),
        "ecs": FakeEcs(),
        "rds": FakeRds(),
        "s3": FakeS3(),
    }


def test_architecture_overview_reads_control_plane_without_personnel_data():
    clients = fake_clients()
    service = ArchitectureService(
        CONFIG, client_factory=lambda name, config: clients[name]
    )

    sections = service.overview()

    assert [section["title"] for section in sections] == [
        "Identity",
        "Delivery",
        "Compute",
        "Data and recovery",
        "Observability and audit",
    ]
    assert {section["status"] for section in sections} == {"READY"}
    rendered_facts = str(sections)
    assert "Administrator" in rendered_facts
    assert "2 running / 2 desired / 0 pending" in rendered_facts
    assert "Multi-AZ: yes" in rendered_facts
    assert "CloudTrail" in rendered_facts


def test_architecture_overview_marks_missing_configuration_without_aws_calls():
    def unexpected_client(name, config):
        raise AssertionError(f"unexpected AWS client: {name}")

    sections = ArchitectureService({}, client_factory=unexpected_client).overview()

    assert {section["status"] for section in sections} == {"UNCONFIGURED"}


def test_architecture_overview_contains_aws_failure_to_one_section():
    clients = fake_clients()

    class DeniedPipeline:
        def get_pipeline_state(self, **request):
            raise ClientError(
                {"Error": {"Code": "AccessDeniedException", "Message": "denied"}},
                "GetPipelineState",
            )

    clients["codepipeline"] = DeniedPipeline()
    sections = ArchitectureService(
        CONFIG, client_factory=lambda name, config: clients[name]
    ).overview()

    delivery = next(section for section in sections if section["title"] == "Delivery")
    assert delivery["status"] == "UNAVAILABLE"
    assert delivery["facts"][0]["value"] == "AccessDeniedException"
    assert (
        next(section for section in sections if section["title"] == "Compute")["status"]
        == "READY"
    )


def test_administrator_control_operations_are_resource_scoped():
    clients = fake_clients()
    service = ArchitectureService(
        CONFIG,
        client_factory=lambda name, config: clients[name],
        clock=lambda: datetime(2026, 7, 23, 4, 5, 6, tzinfo=timezone.utc),
    )

    pipeline = service.start_pipeline()
    deployment = service.redeploy_service()
    snapshot = service.create_database_snapshot()

    assert pipeline["resource_id"] == "pipeline-execution-1"
    assert clients["codepipeline"].started == [{"name": "portal-production"}]
    assert deployment["resource_id"] == "deployment-1"
    assert clients["ecs"].updated == [
        {
            "cluster": "portal-production",
            "service": "portal-production",
            "forceNewDeployment": True,
        }
    ]
    assert snapshot["resource_id"] == ("portal-production-administrator-20260723040506")
    assert clients["rds"].snapshots[0]["DBInstanceIdentifier"] == ("portal-production")


def test_administrator_control_operation_returns_safe_aws_error():
    class DeniedPipeline:
        def start_pipeline_execution(self, **request):
            raise ClientError(
                {"Error": {"Code": "AccessDeniedException", "Message": "secret"}},
                "StartPipelineExecution",
            )

    service = ArchitectureService(
        CONFIG,
        client_factory=lambda name, config: DeniedPipeline(),
    )

    with pytest.raises(ArchitectureOperationError, match="AccessDeniedException"):
        service.start_pipeline()


def test_administrator_control_operation_requires_resource_configuration():
    service = ArchitectureService({})
    with pytest.raises(ArchitectureOperationError, match="ADMIN_DATABASE_IDENTIFIER"):
        service.create_database_snapshot()


def test_recovery_identifier_fits_the_audit_resource_id_column():
    clients = fake_clients()
    config = {**CONFIG, "ADMIN_DATABASE_IDENTIFIER": "d" * 63}
    service = ArchitectureService(
        config,
        client_factory=lambda name, settings: clients[name],
        clock=lambda: datetime(2026, 7, 23, 4, 5, 6, tzinfo=timezone.utc),
    )

    result = service.create_database_snapshot()

    assert len(result["resource_id"]) == 64
    assert result["resource_id"].endswith("-administrator-20260723040506")


def test_floci_recovery_checkpoint_is_explicitly_labelled_and_stored_in_s3():
    clients = fake_clients()
    config = {
        **CONFIG,
        "ADMIN_SNAPSHOT_MODE": "floci-evidence",
        "ADMIN_RECOVERY_BUCKET": "portal-artifact-bucket",
    }
    service = ArchitectureService(
        config,
        client_factory=lambda name, settings: clients[name],
        clock=lambda: datetime(2026, 7, 23, 4, 5, 6, tzinfo=timezone.utc),
    )

    result = service.create_database_snapshot()

    key = "local/evidence/portal-production-administrator-20260723040506.json"
    assert result == {
        "message": (
            "Local recovery checkpoint "
            "portal-production-administrator-20260723040506 recorded "
            "(Floci snapshot substitute)"
        ),
        "resource_id": "portal-production-administrator-20260723040506",
    }
    request = clients["s3"].objects[0]
    assert request["Bucket"] == "portal-artifact-bucket"
    assert request["Key"] == key
    assert request["ContentType"] == "application/json"
    assert request["Metadata"] == {"floci-recovery-checkpoint": "true"}
    assert json.loads(request["Body"]) == {
        "database": "portal-production",
        "identifier": "portal-production-administrator-20260723040506",
        "recorded_at": "20260723040506",
        "substitute": "Floci does not implement the RDS snapshot API",
    }


def test_floci_recovery_checkpoint_returns_safe_s3_error():
    class DeniedS3:
        def put_object(self, **request):
            raise ClientError(
                {"Error": {"Code": "AccessDeniedException", "Message": "secret"}},
                "PutObject",
            )

    service = ArchitectureService(
        {
            **CONFIG,
            "ADMIN_SNAPSHOT_MODE": "floci-evidence",
            "ADMIN_RECOVERY_BUCKET": "portal-artifact-bucket",
        },
        client_factory=lambda name, config: DeniedS3(),
    )

    with pytest.raises(ArchitectureOperationError, match="AccessDeniedException"):
        service.create_database_snapshot()

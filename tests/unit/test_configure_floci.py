from scripts.configure_floci import classify_stack_resource


def stack_resource(logical_id, resource_type, physical_id):
    return {
        "LogicalResourceId": logical_id,
        "ResourceType": resource_type,
        "PhysicalResourceId": physical_id,
        "ResourceStatus": "CREATE_COMPLETE",
    }


def test_inventory_detects_floci_generated_synthetic_physical_id():
    result = classify_stack_resource(
        stack_resource(
            "OperationsDashboard",
            "AWS::CloudWatch::Dashboard",
            "OperationsDashboard-a1b2c3d4",
        )
    )
    assert result["classification"] == "synthetic"
    assert result["handling"] == "application-substitute"
    assert result["acknowledged"] is True


def test_inventory_detects_deliberate_local_stub_type():
    result = classify_stack_resource(
        stack_resource(
            "Database",
            "AWS::Floci::RdsDbInstanceStub",
            "Database-not-a-hex-id",
        )
    )
    assert result["classification"] == "local-stub"
    assert result["handling"] == "direct-api-substitute"


def test_inventory_does_not_guess_that_provider_backed_resource_is_synthetic():
    result = classify_stack_resource(
        stack_resource(
            "ArtifactBucket",
            "AWS::S3::Bucket",
            "army-personnel-portal-local-artifacts",
        )
    )
    assert result["classification"] == "cloudformation-backed"
    assert result["handling"] == "native-cloudformation-provider"


def test_inventory_excludes_provider_backed_route_placeholder_id():
    result = classify_stack_resource(
        stack_resource(
            "PublicDefaultRoute",
            "AWS::EC2::Route",
            "PublicDefaultRoute-a1b2c3d4",
        )
    )
    assert result["classification"] == "cloudformation-backed"
    assert result["detector"] == "provider-backed-placeholder-id-exception"

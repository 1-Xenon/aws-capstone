from portal.aws import create_aws_client


def test_aws_client_factory_uses_the_instance_role_credential_chain(monkeypatch):
    captured = {}

    def fake_client(service_name, **options):
        captured.update(service_name=service_name, **options)
        return "client"

    monkeypatch.setattr("portal.aws.boto3.client", fake_client)

    client = create_aws_client("sns", {"AWS_REGION": "ap-southeast-1"})

    assert client == "client"
    boto_config = captured.pop("config")
    assert boto_config.ignore_configured_endpoint_urls is True
    assert captured == {
        "service_name": "sns",
        "region_name": "ap-southeast-1",
    }


def test_aws_client_factory_uses_dummy_credentials_only_for_an_emulator(
    monkeypatch,
):
    captured = {}

    def fake_client(service_name, **options):
        captured.update(service_name=service_name, **options)
        return "client"

    monkeypatch.setattr("portal.aws.boto3.client", fake_client)

    create_aws_client(
        "secretsmanager",
        {
            "AWS_REGION": "ap-southeast-1",
            "AWS_ENDPOINT_URL": "http://localhost:4566",
        },
    )

    boto_config = captured.pop("config")
    assert boto_config.ignore_configured_endpoint_urls is True
    assert captured == {
        "service_name": "secretsmanager",
        "region_name": "ap-southeast-1",
        "endpoint_url": "http://localhost:4566",
        "aws_access_key_id": "testing",
        "aws_secret_access_key": "testing",
    }

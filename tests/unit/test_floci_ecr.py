from unittest.mock import Mock

from botocore.exceptions import ClientError
import pytest

from scripts.floci_ecr import image_exists, local_registry


@pytest.mark.parametrize(
    ("repository", "registry"),
    [
        (
            "000000000000.dkr.ecr.ap-southeast-1.localhost:5100/portal",
            "000000000000.dkr.ecr.ap-southeast-1.localhost:5100",
        ),
        ("localhost:5100/portal", "localhost:5100"),
        (
            "localhost:5100/000000000000/ap-southeast-1/portal",
            "localhost:5100",
        ),
        ("floci-ecr-registry:5000/portal", "floci-ecr-registry:5000"),
    ],
)
def test_local_registry_accepts_floci_addresses(repository, registry):
    assert local_registry(repository) == registry


def test_local_registry_rejects_aws():
    with pytest.raises(RuntimeError, match="non-local"):
        local_registry("000000000000.dkr.ecr.ap-southeast-1.amazonaws.com/portal")


def test_image_exists_requires_matching_detail_for_floci_empty_response():
    client = Mock()
    client.describe_images.return_value = {"imageDetails": []}
    assert image_exists(client, "portal", "floci-3") is False


def test_image_exists_handles_aws_missing_image_error():
    client = Mock()
    client.describe_images.side_effect = ClientError(
        {"Error": {"Code": "ImageNotFoundException", "Message": "missing"}},
        "DescribeImages",
    )
    assert image_exists(client, "portal", "floci-3") is False


def test_image_exists_accepts_matching_tag():
    client = Mock()
    client.describe_images.return_value = {"imageDetails": [{"imageTags": ["floci-3"]}]}
    assert image_exists(client, "portal", "floci-3") is True

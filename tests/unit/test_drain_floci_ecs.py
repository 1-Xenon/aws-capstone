import pytest

from scripts.drain_floci_ecs import local_endpoint


@pytest.mark.parametrize(
    "endpoint",
    ["http://127.0.0.1:4566", "http://localhost:4566", "http://floci:4566"],
)
def test_local_endpoint_accepts_only_floci_hosts(endpoint):
    assert local_endpoint(endpoint) == endpoint


def test_local_endpoint_rejects_aws():
    with pytest.raises(RuntimeError, match="non-local"):
        local_endpoint("https://ecs.ap-southeast-1.amazonaws.com")

from __future__ import annotations

from http.cookiejar import CookieJar
import os
import re
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener, urlopen

import pytest


pytestmark = [pytest.mark.integration, pytest.mark.floci]


@pytest.fixture(scope="module")
def auth_gateway_url():
    value = os.getenv("FLOCI_AUTH_GATEWAY_URL")
    if not value:
        pytest.skip("set FLOCI_AUTH_GATEWAY_URL to test the local auth gateway")
    return value.rstrip("/")


def sign_in(base_url: str, username: str, password: str):
    opener = build_opener(HTTPCookieProcessor(CookieJar()))
    request = Request(
        f"{base_url}/local-auth/login",
        data=urlencode(
            {
                "username": username,
                "password": password,
                "next": "/dashboard",
            }
        ).encode(),
        method="POST",
    )
    with opener.open(request, timeout=10) as response:  # nosec B310
        assert response.status == 200
        assert response.headers["X-Local-Auth-Gateway"] == "floci-cognito"
    return opener


def test_missing_and_invalid_local_credentials_are_rejected(auth_gateway_url):
    with urlopen(auth_gateway_url, timeout=10) as response:  # nosec B310
        assert "Local Floci sign in" in response.read().decode()

    request = Request(
        f"{auth_gateway_url}/local-auth/login",
        data=urlencode(
            {"username": "alex@example.test", "password": "wrong-password"}
        ).encode(),
        method="POST",
    )
    with pytest.raises(HTTPError) as error:
        urlopen(request, timeout=10)  # nosec B310
    assert error.value.code == 401


def test_floci_user_token_reaches_user_pages_but_not_officer_page(auth_gateway_url):
    opener = sign_in(auth_gateway_url, "alex@example.test", "LocalUser123!")
    with opener.open(
        f"{auth_gateway_url}/orders", timeout=10
    ) as response:  # nosec B310
        assert response.status == 200
        assert "Assignment" in response.read().decode()
    with pytest.raises(HTTPError) as error:
        opener.open(f"{auth_gateway_url}/officer/leave", timeout=10)  # nosec B310
    assert error.value.code == 403


def test_floci_officer_group_reaches_officer_page(auth_gateway_url):
    opener = sign_in(auth_gateway_url, "maya@example.test", "LocalOfficer123!")
    with opener.open(
        f"{auth_gateway_url}/officer/leave", timeout=10
    ) as response:  # nosec B310
        assert response.status == 200
        assert "Leave" in response.read().decode()


def test_floci_administrator_reaches_control_plane_but_not_personnel_pages(
    auth_gateway_url,
):
    opener = sign_in(
        auth_gateway_url,
        "admin@example.test",
        "LocalAdministrator123!",
    )
    with opener.open(
        f"{auth_gateway_url}/administrator/architecture", timeout=15
    ) as response:  # nosec B310
        page = response.read().decode()
    assert "Architecture control" in page
    assert "No default personnel-data access" in page
    assert "UNCONFIGURED" not in page
    assert "UNAVAILABLE" not in page

    with pytest.raises(HTTPError) as error:
        opener.open(f"{auth_gateway_url}/orders", timeout=10)  # nosec B310
    assert error.value.code == 403

    csrf_token = re.search(
        r'name="csrf_token" value="([^"]+)"',
        page,
    ).group(1)
    request = Request(
        f"{auth_gateway_url}/administrator/architecture/create-snapshot",
        data=urlencode({"csrf_token": csrf_token}).encode(),
        method="POST",
    )
    with opener.open(request, timeout=20) as response:  # nosec B310
        result = response.read().decode()
    assert response.status == 200
    assert "Local recovery checkpoint" in result
    assert "Floci snapshot substitute" in result
    assert "ADMIN_RECOVERY_CHECKPOINT_CREATED" in result


def test_direct_portal_does_not_enable_demo_auth():
    portal_url = os.getenv("FLOCI_PORTAL_URL")
    if not portal_url:
        pytest.skip("set FLOCI_PORTAL_URL to verify the direct portal boundary")
    with pytest.raises(HTTPError) as error:
        urlopen(f"{portal_url.rstrip('/')}/dashboard", timeout=10)  # nosec B310
    assert error.value.code == 401

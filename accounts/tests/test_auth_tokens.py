from django.test import override_settings
from django.urls import reverse

import pytest
from rest_framework.test import APIClient

from accounts.tests.factories import UserFactory


pytestmark = pytest.mark.django_db

PASSWORD = "StrongPass1!"


@pytest.fixture
def api_client():
    return APIClient()


# ---------------------------------------------------------
# AUTH TOKEN SECURITY (4 TESTS)
# ---------------------------------------------------------

@override_settings(JWT_COOKIE_SECURE=True)
def test_login_sets_httponly_secure_refresh_cookie(api_client):
    user = UserFactory(phone_number="09120000020", password=PASSWORD)

    response = api_client.post(
        reverse("accounts:login"),
        {"phone": user.phone_number, "password": PASSWORD},
        format="json",
    )

    assert response.status_code == 200
    assert "access" in response.data
    cookie = response.cookies["refresh"]
    assert cookie.value
    assert cookie["httponly"] is True
    assert cookie["secure"] is True
    assert cookie["samesite"] == "Lax"


def test_logout_blacklists_refresh_token_and_clears_cookie(api_client):
    user = UserFactory(phone_number="09120000021", password=PASSWORD)
    login_response = api_client.post(
        reverse("accounts:login"),
        {"phone": user.phone_number, "password": PASSWORD},
        format="json",
    )
    assert login_response.status_code == 200

    response = api_client.post(reverse("accounts:logout"))

    assert response.status_code == 200
    assert response.cookies["refresh"].value == ""


def test_refresh_is_rejected_after_logout(api_client):
    user = UserFactory(phone_number="09120000022", password=PASSWORD)
    login_response = api_client.post(
        reverse("accounts:login"),
        {"phone": user.phone_number, "password": PASSWORD},
        format="json",
    )
    refresh_token = login_response.cookies["refresh"].value

    logout_response = api_client.post(reverse("accounts:logout"))
    assert logout_response.status_code == 200

    api_client.cookies["refresh"] = refresh_token
    response = api_client.post(reverse("accounts:refresh-token"))

    assert response.status_code == 401


def test_refresh_rotation_blacklists_previous_token(api_client):
    user = UserFactory(phone_number="09120000023", password=PASSWORD)
    login_response = api_client.post(
        reverse("accounts:login"),
        {"phone": user.phone_number, "password": PASSWORD},
        format="json",
    )
    old_refresh = login_response.cookies["refresh"].value

    refresh_response = api_client.post(reverse("accounts:refresh-token"))
    assert refresh_response.status_code == 200
    new_refresh = refresh_response.cookies["refresh"].value
    assert new_refresh
    assert new_refresh != old_refresh

    api_client.cookies["refresh"] = old_refresh
    response = api_client.post(reverse("accounts:refresh-token"))

    assert response.status_code == 401

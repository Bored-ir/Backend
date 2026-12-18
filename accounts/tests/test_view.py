
from unittest.mock import patch

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.services.captcha_service import CaptchaVerification
from accounts.tests.factories import UserFactory


pytestmark = pytest.mark.django_db


@pytest.fixture
def api_client():
    return APIClient()


# ---------------------------------------------------------
# OTP VIEW (2 TESTS)
# ---------------------------------------------------------

@patch("accounts.views.otp.CaptchaService.verify")
@patch("accounts.views.otp.send_otp_sms")
@patch("accounts.views.otp.OTPService.generate_and_store_otp")
def test_send_otp_success(
    mock_generate_otp,
    mock_send_sms,
    mock_verify_captcha,
    api_client,
):
    mock_verify_captcha.return_value = CaptchaVerification(
        valid=True, provider="local"
    )
    mock_generate_otp.return_value = "123456"

    response = api_client.post(
        reverse("accounts:send-otp"),
        {
            "phone": "09120000001",
            "captcha_key": "test-captcha-key",
            "captcha_value": "1234",
        },
        format="json",
    )

    assert response.status_code == 200
    assert response.data["message"] == "OTP sent successfully"

    mock_verify_captcha.assert_called_once()
    mock_generate_otp.assert_called_once_with(
        "09120000001",
        purpose="registration",
    )
    mock_send_sms.assert_called_once_with(
        "09120000001",
        "123456",
    )


@patch("accounts.views.otp.CaptchaService.verify")
@patch("accounts.views.otp.OTPService.generate_and_store_otp")
def test_send_otp_rejects_invalid_captcha(
    mock_generate_otp,
    mock_verify_captcha,
    api_client,
):
    mock_verify_captcha.return_value = CaptchaVerification(
        valid=False, provider="local"
    )

    response = api_client.post(
        reverse("accounts:send-otp"),
        {
            "phone": "09120000001",
            "captcha_key": "invalid-key",
            "captcha_value": "wrong-value",
        },
        format="json",
    )

    assert response.status_code == 400
    mock_generate_otp.assert_not_called()


@patch("accounts.views.otp.CaptchaService.verify")
@patch("accounts.views.otp.OTPService.generate_and_store_otp")
def test_send_otp_requires_captcha(
    mock_generate_otp,
    mock_verify_captcha,
    api_client,
):
    response = api_client.post(
        reverse("accounts:send-otp"),
        {"phone": "09120000001"},
        format="json",
    )

    assert response.status_code == 400
    mock_verify_captcha.assert_not_called()
    mock_generate_otp.assert_not_called()


@patch("accounts.views.otp.CaptchaService.verify")
@patch("accounts.views.otp.OTPService.generate_and_store_otp")
def test_send_otp_handles_provider_outage(
    mock_generate_otp,
    mock_verify_captcha,
    api_client,
):
    mock_verify_captcha.return_value = CaptchaVerification(
        valid=False, provider="turnstile", provider_unavailable=True
    )

    response = api_client.post(
        reverse("accounts:send-otp"),
        {
            "phone": "09120000001",
            "captcha_token": "turnstile-token",
        },
        format="json",
    )

    assert response.status_code == 503
    assert response.data["fallback_provider"] == "local"
    mock_generate_otp.assert_not_called()


# ---------------------------------------------------------
# FORGOT PASSWORD VIEW (3 TESTS)
# ---------------------------------------------------------

@patch("accounts.views.password_forgot.CaptchaService.verify")
@patch("accounts.views.password_forgot.send_otp_sms")
@patch("accounts.views.password_forgot.OTPService.generate_and_store_otp")
def test_forgot_password_success(
    mock_generate_otp,
    mock_send_sms,
    mock_verify_captcha,
    api_client,
):
    user = UserFactory(phone_number="09120000010")
    mock_verify_captcha.return_value = CaptchaVerification(
        valid=True, provider="local"
    )
    mock_generate_otp.return_value = "123456"

    response = api_client.post(
        reverse("accounts:password-forgot"),
        {
            "phone": user.phone_number,
            "captcha_key": "test-captcha-key",
            "captcha_value": "1234",
        },
        format="json",
    )

    assert response.status_code == 200
    assert response.data["message"] == "OTP sent successfully."
    mock_verify_captcha.assert_called_once()
    mock_generate_otp.assert_called_once_with(
        phone=user.phone_number,
        purpose="forgot_password",
    )
    mock_send_sms.assert_called_once_with(user.phone_number, "123456")


@patch("accounts.views.password_forgot.CaptchaService.verify")
@patch("accounts.views.password_forgot.OTPService.generate_and_store_otp")
def test_forgot_password_rejects_invalid_captcha(
    mock_generate_otp,
    mock_verify_captcha,
    api_client,
):
    user = UserFactory(phone_number="09120000011")
    mock_verify_captcha.return_value = CaptchaVerification(
        valid=False, provider="local"
    )

    response = api_client.post(
        reverse("accounts:password-forgot"),
        {
            "phone": user.phone_number,
            "captcha_key": "invalid-key",
            "captcha_value": "wrong-value",
        },
        format="json",
    )

    assert response.status_code == 400
    mock_generate_otp.assert_not_called()


@patch("accounts.views.password_forgot.CaptchaService.verify")
@patch("accounts.views.password_forgot.OTPService.generate_and_store_otp")
def test_forgot_password_requires_captcha(
    mock_generate_otp,
    mock_verify_captcha,
    api_client,
):
    user = UserFactory(phone_number="09120000012")

    response = api_client.post(
        reverse("accounts:password-forgot"),
        {"phone": user.phone_number},
        format="json",
    )

    assert response.status_code == 400
    mock_verify_captcha.assert_not_called()
    mock_generate_otp.assert_not_called()


@patch("accounts.views.password_forgot.CaptchaService.verify")
@patch("accounts.views.password_forgot.OTPService.generate_and_store_otp")
def test_forgot_password_checks_captcha_before_user_existence(
    mock_generate_otp,
    mock_verify_captcha,
    api_client,
):
    mock_verify_captcha.return_value = CaptchaVerification(
        valid=False, provider="local"
    )

    response = api_client.post(
        reverse("accounts:password-forgot"),
        {
            "phone": "09129999999",
            "captcha_key": "invalid-key",
            "captcha_value": "wrong-value",
        },
        format="json",
    )

    assert response.status_code == 400
    assert "captcha_value" in response.data
    assert "phone" not in response.data
    mock_generate_otp.assert_not_called()


@patch("accounts.views.password_forgot.CaptchaService.verify")
@patch("accounts.views.password_forgot.OTPService.generate_and_store_otp")
def test_forgot_password_rejects_unknown_phone_after_captcha(
    mock_generate_otp,
    mock_verify_captcha,
    api_client,
):
    mock_verify_captcha.return_value = CaptchaVerification(
        valid=True, provider="local"
    )

    response = api_client.post(
        reverse("accounts:password-forgot"),
        {
            "phone": "09129999999",
            "captcha_key": "test-captcha-key",
            "captcha_value": "1234",
        },
        format="json",
    )

    assert response.status_code == 400
    assert "phone" in response.data
    mock_generate_otp.assert_not_called()

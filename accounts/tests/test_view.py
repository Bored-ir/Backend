
from unittest.mock import patch

import pytest
from django.urls import reverse
from rest_framework.test import APIClient


pytestmark = pytest.mark.django_db


@pytest.fixture
def api_client():
    return APIClient()


# ---------------------------------------------------------
# OTP VIEW (2 TESTS)
# ---------------------------------------------------------

@patch("accounts.views.otp.CaptchaService.verify_and_consume")
@patch("accounts.views.otp.send_otp_sms")
@patch("accounts.views.otp.OTPService.generate_and_store_otp")
def test_send_otp_success(
    mock_generate_otp,
    mock_send_sms,
    mock_verify_captcha,
    api_client,
):
    mock_verify_captcha.return_value = True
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


@patch("accounts.views.otp.CaptchaService.verify_and_consume")
@patch("accounts.views.otp.OTPService.generate_and_store_otp")
def test_send_otp_rejects_invalid_captcha(
    mock_generate_otp,
    mock_verify_captcha,
    api_client,
):
    mock_verify_captcha.return_value = False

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

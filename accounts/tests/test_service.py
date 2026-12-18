
from datetime import timedelta
from unittest.mock import patch

import requests
import pytest
from django.core.cache import cache
from django.utils import timezone

from captcha.models import CaptchaStore

from accounts.models import OTP
from accounts.services.captcha_service import (
    PROVIDER_LOCAL,
    PROVIDER_TURNSTILE,
    CaptchaService,
    CaptchaVerification,
)
from accounts.services.otp_service import OTPService
from accounts.tests.factories import OTPFactory


pytestmark = pytest.mark.django_db


# ---------------------------------------------------------
# CAPTCHA SERVICE (3 TESTS)
# ---------------------------------------------------------

def test_captcha_verify_and_consume_success():
    captcha = CaptchaStore.objects.create(
        challenge="test",
        response="AbC123",
        hashkey="test-captcha-key",
        expiration=timezone.now() + timedelta(minutes=5),
    )

    result = CaptchaService.verify_and_consume(
        captcha_key=captcha.hashkey,
        captcha_value=" abc123 ",
    )

    assert result is True
    assert not CaptchaStore.objects.filter(
        hashkey=captcha.hashkey
    ).exists()


def test_captcha_rejects_incorrect_answer():
    captcha = CaptchaStore.objects.create(
        challenge="test",
        response="AbC123",
        hashkey="wrong-answer-key",
        expiration=timezone.now() + timedelta(minutes=5),
    )

    result = CaptchaService.verify_and_consume(
        captcha_key=captcha.hashkey,
        captcha_value="wrong-answer",
    )

    assert result is False


def test_captcha_rejects_nonexistent_key():
    result = CaptchaService.verify_and_consume(
        captcha_key="nonexistent-key",
        captcha_value="1234",
    )

    assert result is False


# ---------------------------------------------------------
# CAPTCHA PROVIDER / FALLBACK TESTS
# ---------------------------------------------------------

@patch("accounts.services.captcha_service.requests.post")
def test_verify_turnstile_success(mock_post, settings):
    settings.CAPTCHA_PROVIDER = PROVIDER_TURNSTILE
    settings.TURNSTILE_SITE_KEY = "site-key"
    settings.TURNSTILE_SECRET_KEY = "secret-key"
    cache.clear()
    mock_post.return_value.json.return_value = {"success": True}
    mock_post.return_value.raise_for_status.return_value = None

    result = CaptchaService.verify(captcha_token="turnstile-token")

    assert result == CaptchaVerification(valid=True, provider=PROVIDER_TURNSTILE)
    mock_post.assert_called_once()


@patch("accounts.services.captcha_service.requests.post")
def test_verify_turnstile_rejects_invalid_token(mock_post, settings):
    settings.TURNSTILE_SECRET_KEY = "secret-key"
    cache.clear()
    mock_post.return_value.json.return_value = {"success": False}
    mock_post.return_value.raise_for_status.return_value = None

    result = CaptchaService.verify(captcha_token="bad-token")

    assert result.valid is False
    assert result.provider == PROVIDER_TURNSTILE
    assert result.provider_unavailable is False


@patch("accounts.services.captcha_service.requests.post")
def test_verify_turnstile_outage_falls_back_to_local(mock_post, settings):
    settings.TURNSTILE_SECRET_KEY = "secret-key"
    settings.CAPTCHA_FALLBACK_TO_LOCAL = True
    cache.clear()
    mock_post.side_effect = requests.ConnectionError("provider down")

    captcha = CaptchaStore.objects.create(
        challenge="test",
        response="AbC123",
        hashkey="fallback-key",
        expiration=timezone.now() + timedelta(minutes=5),
    )

    result = CaptchaService.verify(
        captcha_token="turnstile-token",
        captcha_key=captcha.hashkey,
        captcha_value="abc123",
    )

    assert result == CaptchaVerification(valid=True, provider=PROVIDER_LOCAL)
    assert CaptchaService._is_provider_in_outage() is True


@patch("accounts.services.captcha_service.requests.post")
def test_verify_turnstile_outage_without_local_marks_unavailable(mock_post, settings):
    settings.TURNSTILE_SECRET_KEY = "secret-key"
    cache.clear()
    mock_post.side_effect = requests.Timeout("provider timeout")

    result = CaptchaService.verify(captcha_token="turnstile-token")

    assert result.valid is False
    assert result.provider_unavailable is True


def test_get_active_provider_switches_to_local_during_outage(settings):
    settings.CAPTCHA_PROVIDER = PROVIDER_TURNSTILE
    settings.TURNSTILE_SITE_KEY = "site-key"
    settings.TURNSTILE_SECRET_KEY = "secret-key"
    cache.clear()

    assert CaptchaService.get_active_provider() == PROVIDER_TURNSTILE

    CaptchaService._mark_provider_outage()

    assert CaptchaService.get_active_provider() == PROVIDER_LOCAL


def test_verify_otp_success_and_mark_as_used():
    otp = OTPFactory(
        destination="09120000002",
        code="123456",
        purpose="registration",
        is_used=False,
        expires_at=timezone.now() + timedelta(minutes=5),
    )

    success, message, verified_otp = OTPService.verify_otp(
        phone=otp.destination,
        code="123456",
        purpose="registration",
    )

    assert success is True
    assert message == "OK"

    otp.refresh_from_db()

    assert otp.is_used is True
    assert verified_otp.pk == otp.pk


def test_verify_otp_rejects_incorrect_code():
    otp = OTPFactory(
        destination="09120000003",
        code="123456",
        purpose="registration",
        is_used=False,
        expires_at=timezone.now() + timedelta(minutes=5),
    )

    success, message, verified_otp = OTPService.verify_otp(
        phone=otp.destination,
        code="000000",
        purpose="registration",
    )

    assert success is False
    assert verified_otp is None

    otp.refresh_from_db()
    assert otp.is_used is False


def test_verify_otp_rejects_expired_code():
    otp = OTPFactory(
        destination="09120000004",
        code="123456",
        purpose="registration",
        is_used=False,
        expires_at=timezone.now() - timedelta(minutes=5),
    )

    success, message, verified_otp = OTPService.verify_otp(
        phone=otp.destination,
        code="123456",
        purpose="registration",
    )

    assert success is False
    assert verified_otp is None


def test_verify_otp_rejects_already_used_code():
    otp = OTPFactory(
        destination="09120000005",
        code="123456",
        purpose="registration",
        is_used=True,
        expires_at=timezone.now() + timedelta(minutes=5),
    )

    success, message, verified_otp = OTPService.verify_otp(
        phone=otp.destination,
        code="123456",
        purpose="registration",
    )

    assert success is False
    assert verified_otp is None

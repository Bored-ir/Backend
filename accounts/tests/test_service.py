
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.utils import timezone

from captcha.models import CaptchaStore

from accounts.models import OTP
from accounts.services.captcha_service import CaptchaService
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
# OTP SERVICE (5 TESTS)
# ---------------------------------------------------------

def test_generate_and_store_otp():
    phone = "09120000001"

    with patch(
        "accounts.services.otp_service.random.randint",
        return_value=123456,
    ):
        code = OTPService.generate_and_store_otp(
            phone=phone,
            purpose="registration",
        )

    assert code == "123456"

    otp = OTP.objects.get(
        destination=phone,
        purpose="registration",
    )

    assert otp.code == code
    assert otp.is_verified is False
    assert otp.is_used is False
    assert otp.verified_at is None
    assert otp.expires_at > timezone.now()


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

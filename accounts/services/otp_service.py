# users/services/otp_service.py
import secrets
from datetime import timedelta
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.utils import timezone
from accounts.models import OTP
from sms_ir import SmsIr


class OTPService:
    @staticmethod
    def generate_and_store_otp(phone: str, purpose: str) -> str:
        code = str(secrets.randbelow(900000) + 100000)
        expires_at = timezone.now() + timedelta(minutes=settings.OTP_EXPIRY_MINUTES)

        with transaction.atomic():
            OTP.objects.filter(
                destination=phone,
                purpose=purpose,
                is_used=False,
            ).update(is_used=True)

            OTP.objects.create(
                destination=phone,
                code=code,
                purpose=purpose,
                expires_at=expires_at,
                is_verified=False,
                verified_at=None,
            )

        return code

    @staticmethod
    def verify_otp(phone: str, code: str, purpose: str):
        with transaction.atomic():
            try:
                otp_obj = OTP.objects.select_for_update().filter(
                    destination=phone, purpose=purpose
                ).latest("created_at")
            except OTP.DoesNotExist:
                return False, "OTP not found", None

            if otp_obj.is_used:
                return False, "OTP already used", None

            if otp_obj.expires_at <= timezone.now():
                return False, "OTP expired", None

            if purpose == "forgot_password" and otp_obj.is_verified:
                return False, "OTP already verified", None

            if otp_obj.attempt_count >= settings.OTP_MAX_ATTEMPTS:
                return False, "OTP attempt limit exceeded", None

            if otp_obj.code != code:
                otp_obj.attempt_count += 1
                otp_obj.save(update_fields=["attempt_count"])
                if otp_obj.attempt_count >= settings.OTP_MAX_ATTEMPTS:
                    return False, "OTP attempt limit exceeded", None
                return False, "Invalid OTP", None

            if purpose == "forgot_password":
                otp_obj.is_verified = True
                otp_obj.verified_at = timezone.now()
                otp_obj.save(update_fields=["is_verified", "verified_at"])
                return True, "OK", otp_obj

            otp_obj.is_used = True
            otp_obj.save(update_fields=["is_used"])
            return True, "OK", otp_obj


def send_otp_sms(phone, code):
    if not settings.SMS_IR_API_KEY:
        raise ImproperlyConfigured("SMS_IR_API_KEY is not configured.")

    sms_ir = SmsIr(settings.SMS_IR_API_KEY, phone)
    result = sms_ir.send_verify_code(
        number=phone,
        template_id=870706,
        parameters=[
            {
                "name": "CODE",
                "value": str(code),
            }
        ],
    )
    return result

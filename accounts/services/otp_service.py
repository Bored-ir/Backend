# users/services/otp_service.py
import random
from datetime import timedelta
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils import timezone
from accounts.models import OTP
from sms_ir import SmsIr


class OTPService:
    @staticmethod
    def generate_and_store_otp(phone: str, purpose: str) -> str:
        code = str(random.randint(100000, 999999))
        expires_at = timezone.now() + timedelta(minutes=5)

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
    def verify_otp(phone: str, code: str, purpose: str, expire_minutes: int = 6):
        try:
            otp_obj = OTP.objects.filter(destination=phone, purpose=purpose).latest(
                "created_at"
            )
        except OTP.DoesNotExist:
            return False, "OTP not found", None

        if otp_obj.is_used:
            return False, "OTP already used", None

        if otp_obj.expires_at < timezone.now():
            return False, "OTP expired", None

        if otp_obj.code != code:
            return False, "Invalid OTP", None

        if purpose == "forgot_password":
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

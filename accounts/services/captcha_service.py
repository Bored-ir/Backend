from django.db import transaction
from django.utils import timezone

from captcha.models import CaptchaStore


class CaptchaService:

    @staticmethod
    def verify_and_consume(captcha_key: str, captcha_value: str) -> bool:
        if not captcha_key or not captcha_value:
            return False

        with transaction.atomic():
            captcha = (
                CaptchaStore.objects.select_for_update()
                .filter(hashkey=captcha_key)
                .first()
            )

            if captcha is None:
                return False

            is_valid = (
                captcha.expiration > timezone.now()
                and captcha.response.casefold() == captcha_value.strip().casefold()
            )

            captcha.delete()

            return is_valid

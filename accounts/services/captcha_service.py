import logging
from dataclasses import dataclass

import requests
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from captcha.models import CaptchaStore


logger = logging.getLogger(__name__)

PROVIDER_LOCAL = "local"
PROVIDER_TURNSTILE = "turnstile"

_DEFAULT_TURNSTILE_VERIFY_URL = (
    "https://challenges.cloudflare.com/turnstile/v0/siteverify"
)
_OUTAGE_CACHE_KEY = "captcha:provider:turnstile:outage"


@dataclass(frozen=True)
class CaptchaVerification:
    valid: bool
    provider: str
    provider_unavailable: bool = False


class CaptchaService:

    @staticmethod
    def get_active_provider() -> str:
        """Return the provider that clients should use for a new challenge."""
        configured = getattr(settings, "CAPTCHA_PROVIDER", PROVIDER_LOCAL)
        if configured != PROVIDER_TURNSTILE:
            return PROVIDER_LOCAL

        if not (
            getattr(settings, "TURNSTILE_SITE_KEY", "")
            and getattr(settings, "TURNSTILE_SECRET_KEY", "")
        ):
            return PROVIDER_LOCAL

        if CaptchaService._is_provider_in_outage():
            return PROVIDER_LOCAL

        return PROVIDER_TURNSTILE

    @staticmethod
    def verify(
        *,
        captcha_key: str | None = None,
        captcha_value: str | None = None,
        captcha_token: str | None = None,
    ) -> CaptchaVerification:
        """Verify a CAPTCHA answer from either the external or local provider.

        When the external provider is unreachable, the service falls back to the
        local captcha if the client supplied a local challenge, otherwise it
        signals that the provider is unavailable so the client can retry with
        the local challenge.
        """
        if captcha_token:
            turnstile_result = CaptchaService._verify_turnstile(captcha_token)
            if turnstile_result is not None:
                return CaptchaVerification(
                    valid=turnstile_result,
                    provider=PROVIDER_TURNSTILE,
                )

            CaptchaService._mark_provider_outage()
            if (
                getattr(settings, "CAPTCHA_FALLBACK_TO_LOCAL", True)
                and captcha_key
                and captcha_value
            ):
                return CaptchaVerification(
                    valid=CaptchaService.verify_and_consume(
                        captcha_key, captcha_value
                    ),
                    provider=PROVIDER_LOCAL,
                )
            return CaptchaVerification(
                valid=False,
                provider=PROVIDER_TURNSTILE,
                provider_unavailable=True,
            )

        if captcha_key and captcha_value:
            return CaptchaVerification(
                valid=CaptchaService.verify_and_consume(
                    captcha_key, captcha_value
                ),
                provider=PROVIDER_LOCAL,
            )

        return CaptchaVerification(valid=False, provider=PROVIDER_LOCAL)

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

    @staticmethod
    def _verify_turnstile(token: str) -> bool | None:
        """Return True/False for a verified token, or None if the provider failed."""
        secret_key = getattr(settings, "TURNSTILE_SECRET_KEY", "")
        if not secret_key:
            return None

        verify_url = getattr(
            settings, "TURNSTILE_VERIFY_URL", _DEFAULT_TURNSTILE_VERIFY_URL
        )
        timeout = getattr(settings, "TURNSTILE_TIMEOUT_SECONDS", 5.0)

        try:
            response = requests.post(
                verify_url,
                data={"secret": secret_key, "response": token},
                timeout=timeout,
            )
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError):
            logger.warning(
                "Turnstile verification request failed; treating provider as unavailable.",
                extra={"event": "captcha.turnstile.unavailable"},
                exc_info=True,
            )
            return None

        return bool(payload.get("success"))

    @staticmethod
    def _is_provider_in_outage() -> bool:
        try:
            return bool(cache.get(_OUTAGE_CACHE_KEY))
        except Exception:
            return False

    @staticmethod
    def _mark_provider_outage() -> None:
        timeout = getattr(settings, "CAPTCHA_PROVIDER_OUTAGE_SECONDS", 60)
        try:
            cache.set(_OUTAGE_CACHE_KEY, True, timeout=timeout)
        except Exception:
            logger.debug("Failed to record CAPTCHA provider outage.")

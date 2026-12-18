from django.conf import settings
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from captcha.models import CaptchaStore
from captcha.helpers import captcha_image_url

from drf_spectacular.utils import OpenApiResponse, extend_schema
from accounts.serializers.api_responses import CaptchaResponseSerializer
from accounts.services.captcha_service import (
    PROVIDER_TURNSTILE,
    CaptchaService,
)


class CaptchaView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        tags=["Auth"],
        summary="Generate CAPTCHA",
        description=(
            "Generates a new CAPTCHA challenge. Returns the active provider and "
            "either a local challenge key/image URL or the external site key."
        ),
        responses={
            200: CaptchaResponseSerializer,
            503: OpenApiResponse(description="CAPTCHA service is unavailable."),
        },
    )
    def get(self, request):
        provider = CaptchaService.get_active_provider()
        if provider == PROVIDER_TURNSTILE:
            return Response(
                {
                    "provider": PROVIDER_TURNSTILE,
                    "site_key": settings.TURNSTILE_SITE_KEY,
                }
            )

        captcha_key = CaptchaStore.generate_key()
        image_url = captcha_image_url(captcha_key)

        return Response(
            {
                "provider": provider,
                "captcha_key": captcha_key,
                "captcha_image": request.build_absolute_uri(image_url),
            }
        )

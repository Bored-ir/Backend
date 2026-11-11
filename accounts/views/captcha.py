from rest_framework.views import APIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from captcha.models import CaptchaStore
from captcha.helpers import captcha_image_url

from drf_spectacular.utils import OpenApiResponse, extend_schema
from accounts.serializers.api_responses import CaptchaResponseSerializer


class CaptchaView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        tags=["Auth"],
        summary="Generate CAPTCHA",
        description=(
            "Generates a new CAPTCHA challenge and returns " "its key and image URL."
        ),
        responses={
            200: CaptchaResponseSerializer,
            503: OpenApiResponse(description="CAPTCHA service is unavailable."),
        },
    )
    def get(self, request):
        captcha_key = CaptchaStore.generate_key()
        image_url = captcha_image_url(captcha_key)

        return Response(
            {
                "captcha_key": captcha_key,
                "captcha_image": request.build_absolute_uri(image_url),
            }
        )

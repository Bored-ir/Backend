import logging
from rest_framework.generics import CreateAPIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.exceptions import ValidationError
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view


from accounts.serializers.password_forgot import ForgotPasswordSerializer
from accounts.serializers.api_responses import MessageResponseSerializer
from accounts.models import User
from accounts.services.captcha_service import CaptchaService
from accounts.services.otp_service import OTPService, send_otp_sms

logger = logging.getLogger(__name__)


@extend_schema_view(
    post=extend_schema(
        tags=["Password"],
        summary="Request a password-reset OTP",
        description="Sends a password-reset OTP to an existing account's phone number.",
        request=ForgotPasswordSerializer,
        responses={
            200: MessageResponseSerializer,
            400: OpenApiResponse(description="Phone number is invalid or no account exists."),
            502: OpenApiResponse(description="OTP SMS could not be sent."),
            503: OpenApiResponse(description="CAPTCHA service is unavailable."),
        },
    )
)
class ForgotPasswordView(CreateAPIView):
    serializer_class = ForgotPasswordSerializer
    permission_classes = [AllowAny]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        verification = CaptchaService.verify(
            captcha_key=serializer.validated_data.get("captcha_key"),
            captcha_value=serializer.validated_data.get("captcha_value"),
            captcha_token=serializer.validated_data.get("captcha_token"),
        )

        if verification.provider_unavailable:
            return Response(
                {
                    "message": "The CAPTCHA service is temporarily unavailable. Please try again.",
                    "fallback_provider": "local",
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        if not verification.valid:
            raise ValidationError({
                "captcha_value": "The security code is incorrect, or it has expired."
            })

        phone = serializer.validated_data["phone"]

        if not User.objects.filter(phone_number=phone).exists():
            raise ValidationError(
                {"phone": "User with this phone does not exist."}
            )

        otp = OTPService.generate_and_store_otp(
            phone=phone, purpose="forgot_password"
        )

        try:
            send_otp_sms(phone, otp)
        except Exception:
            logger.exception("Failed to send password-reset OTP SMS", extra={"event": "otp.send.failed", "purpose": "forgot_password"})
            return Response(
                {
                    "message": "There was a problem sending the OTP SMS. Please try again later."
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )

        return Response(
            {"message": "OTP sent successfully."},
            status=status.HTTP_200_OK,
        )

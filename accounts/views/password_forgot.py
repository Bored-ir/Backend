import logging
from rest_framework.generics import CreateAPIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view


from accounts.serializers.password_forgot import ForgotPasswordSerializer
from accounts.serializers.api_responses import MessageResponseSerializer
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
        },
    )
)
class ForgotPasswordView(CreateAPIView):
    serializer_class = ForgotPasswordSerializer
    permission_classes = [AllowAny]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        phone = serializer.validated_data["phone"]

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

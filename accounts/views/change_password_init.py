import logging
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from drf_spectacular.utils import OpenApiResponse, extend_schema
from accounts.services.otp_service import OTPService, send_otp_sms
from accounts.serializers.api_responses import PasswordChangeOtpResponseSerializer

logger = logging.getLogger(__name__)


class ChangePasswordRequestOTPView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Password"],
        summary="Request a password-change OTP",
        description="Sends an OTP to the authenticated user's registered phone number. No request body is required.",
        request=None,
        responses={
            200: PasswordChangeOtpResponseSerializer,
            400: OpenApiResponse(description="The account has no registered phone number."),
            401: OpenApiResponse(description="Authentication required."),
            502: OpenApiResponse(description="OTP SMS could not be sent."),
        },
    )
    def post(self, request, *args, **kwargs):
        user = request.user
        phone = getattr(user, "phone", None)

        if not phone:
            return Response(
                {"message": "No phone number is registered for this user."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Using 'forgot_password' purpose to maintain compatibility with existing verify/reset logic
        otp = OTPService.generate_and_store_otp(phone=phone, purpose="forgot_password")

        try:
            send_otp_sms(phone, otp)
        except Exception:
            logger.exception("Failed to send password-change OTP SMS", extra={"event": "otp.send.failed", "purpose": "change_password"})
            return Response(
                {
                    "message": "There was a problem sending the OTP SMS. Please try again later."
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )

        return Response(
            {"message": "OTP sent successfully.", "phone": phone},
            status=status.HTTP_200_OK,
        )

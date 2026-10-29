import logging
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from drf_yasg.utils import swagger_auto_schema
from django.utils.decorators import method_decorator
from accounts.services.otp_service import OTPService, send_otp_sms

logger = logging.getLogger(__name__)


@method_decorator(
    name="post",
    decorator=swagger_auto_schema(
        tags=["Password"],
        operation_description="Request an OTP for password change. The phone number is automatically retrieved from the authenticated user's profile.",
        responses={
            200: "OTP sent successfully.",
            400: "User does not have a valid phone number.",
            502: "SMS sending failed.",
        },
    ),
)
class ChangePasswordRequestOTPView(APIView):
    permission_classes = [IsAuthenticated]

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
        except Exception as e:
            logger.error(
                f"Failed to send change-password OTP to {phone}: {e}", exc_info=True
            )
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

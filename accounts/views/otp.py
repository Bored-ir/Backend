import logging
from rest_framework.generics import CreateAPIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny
from drf_spectacular.utils import extend_schema

from accounts.serializers.otp import SendOTPSerializer
from accounts.services.otp_service import OTPService, send_otp_sms

logger = logging.getLogger(__name__)


class SendOTPView(CreateAPIView):
    serializer_class = SendOTPSerializer
    permission_classes = [AllowAny]

    @extend_schema(tags=["OTP"])
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        phone = serializer.validated_data["phone"]

        otp = OTPService.generate_and_store_otp(phone, purpose="registration")
        try:
            send_otp_sms(phone, otp)
        except Exception as e:
            logger.error(f"Failed to send OTP SMS to {phone}: {e}", exc_info=True)
            return Response(
                {
                    "message": "There was a problem sending the OTP SMS. Please try again later."
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )

        return Response({"message": "OTP sent successfully"}, status=status.HTTP_200_OK)

import logging
from rest_framework.generics import CreateAPIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny
from drf_yasg.utils import swagger_auto_schema
from django.utils.decorators import method_decorator


from accounts.serializers.password_forgot import ForgotPasswordSerializer
from accounts.services.otp_service import OTPService, send_otp_sms

logger = logging.getLogger(__name__)


@method_decorator(name='post',decorator=swagger_auto_schema(tags=["Password"]))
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
        except Exception as e:
            logger.error(
                f"Failed to send forgot-password OTP to {phone}: {e}", exc_info=True
            )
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

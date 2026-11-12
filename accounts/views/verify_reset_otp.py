from django.utils import timezone
from rest_framework.generics import CreateAPIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view


from accounts.serializers.verify_reset_otp import VerifyResetOTPSerializer
from accounts.services.otp_service import OTPService
from accounts.serializers.api_responses import MessageResponseSerializer

@extend_schema_view(
    post=extend_schema(
        tags=["OTP"],
        summary="Verify a password-reset OTP",
        description="Validates the OTP for the supplied phone number and marks it verified for password reset.",
        request=VerifyResetOTPSerializer,
        responses={
            200: MessageResponseSerializer,
            400: OpenApiResponse(description="OTP is invalid or expired."),
        },
    )
)
class VerifyResetOTPView(CreateAPIView):
    serializer_class = VerifyResetOTPSerializer
    permission_classes = [AllowAny]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        phone = serializer.validated_data["phone"]
        code = serializer.validated_data["otp"]

        is_valid, message, otp_obj = OTPService.verify_otp(
            phone=phone,
            code=code,
            purpose="forgot_password",
        )

        if not is_valid:
            return Response({"message": message}, status=status.HTTP_400_BAD_REQUEST)

        otp_obj.is_verified = True
        otp_obj.verified_at = timezone.now()
        otp_obj.save(update_fields=["is_verified", "verified_at"])

        return Response(
            {"message": "OTP verified successfully."}, status=status.HTTP_200_OK
        )

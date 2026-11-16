from datetime import timedelta
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.generics import CreateAPIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view


from accounts.models import User, OTP
from accounts.serializers.reset_password import ResetPasswordSerializer
from accounts.serializers.api_responses import MessageResponseSerializer

@extend_schema_view(
    post=extend_schema(
        tags=["Password"],
        summary="Reset password",
        description="Sets a new password using a recently verified OTP for the supplied phone number.",
        request=ResetPasswordSerializer,
        responses={
            200: MessageResponseSerializer,
            400: OpenApiResponse(description="No valid verified OTP exists, it expired, or password data is invalid."),
        },
    )
)
class ResetPasswordView(CreateAPIView):
    serializer_class = ResetPasswordSerializer
    permission_classes = [AllowAny]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        phone = serializer.validated_data["phone"]
        password = serializer.validated_data["password"]

        with transaction.atomic():
            otp_obj = (
                OTP.objects.select_for_update()
                .filter(
                    destination=phone,
                    purpose="forgot_password",
                    is_verified=True,
                    is_used=False,
                )
                .order_by("-created_at")
                .first()
            )

            if not otp_obj:
                return Response(
                    {"message": "Verified OTP not found."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if (
                otp_obj.verified_at is None
                or otp_obj.verified_at
                < timezone.now() - timedelta(minutes=settings.OTP_EXPIRY_MINUTES)
            ):
                return Response(
                    {"message": "Verified OTP expired."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            user = User.objects.select_for_update().get(phone_number=phone)
            user.set_password(password)
            user.save()

            otp_obj.is_used = True
            otp_obj.save(update_fields=["is_used"])

        return Response(
            {"message": "Password reset successfully."},
            status=status.HTTP_200_OK,
        )

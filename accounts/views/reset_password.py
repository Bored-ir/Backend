from datetime import timedelta
from django.utils import timezone
from rest_framework.generics import CreateAPIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny
from drf_yasg.utils import swagger_auto_schema
from django.utils.decorators import method_decorator


from accounts.models import User, OTP
from accounts.serializers.reset_password import ResetPasswordSerializer

@method_decorator(name='post',decorator=swagger_auto_schema(tags=["Password"]))
class ResetPasswordView(CreateAPIView):
    serializer_class = ResetPasswordSerializer
    permission_classes = [AllowAny]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        phone = serializer.validated_data["phone"]
        password = serializer.validated_data["password"]

        otp_obj = (
            OTP.objects.filter(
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

        if otp_obj.verified_at < timezone.now() - timedelta(minutes=5):
            return Response(
                {"message": "Verified OTP expired."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = User.objects.get(phone_number=phone)
        user.set_password(password)
        user.save()

        otp_obj.is_used = True
        otp_obj.save(update_fields=["is_used"])

        return Response(
            {"message": "Password reset successfully."},
            status=status.HTTP_200_OK,
        )

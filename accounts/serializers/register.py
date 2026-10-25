from rest_framework import serializers
from django.contrib.auth import get_user_model
from accounts.utils.validators import validate_iran_phone
from accounts.services.otp_service import OTPService
import re

User = get_user_model()
PASSWORD_REGEX = (
    r'^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[!@#$%^&*(),.?":{}|<>_+=\-\[\]\\\/]).{8,}$'
)


class RegisterSerializer(serializers.Serializer):
    phone = serializers.CharField(validators=[validate_iran_phone], write_only=True)
    otp = serializers.CharField(max_length=6, write_only=True)
    password = serializers.CharField(write_only=True)
    confirm_password = serializers.CharField(write_only=True)

    # Output fields
    id = serializers.IntegerField(read_only=True)
    phone_number = serializers.CharField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)

    def validate_phone(self, value):
        if User.objects.filter(phone_number=value).exists():
            raise serializers.ValidationError(
                "This phone number is already registered."
            )
        return value

    def validate_password(self, value):
        if not re.match(PASSWORD_REGEX, value):
            raise serializers.ValidationError(
                "Password must contain at least 8 characters including uppercase, lowercase, number, and special character."
            )
        return value

    def validate(self, data):
        ok, message, _ = OTPService.verify_otp(
            data["phone"], data["otp"], purpose="registration"
        )
        if not ok:
            raise serializers.ValidationError({"otp": message})

        if data["password"] != data["confirm_password"]:
            raise serializers.ValidationError(
                {"confirm_password": "Passwords do not match."}
            )
        return data

    def create(self, validated_data):
        validated_data.pop("confirm_password", None)

        user = User.objects.create_user(
            phone_number=validated_data["phone"],
            password=validated_data["password"],
            display_name=validated_data["phone"],
            is_phone_verified=True,
        )
        return user

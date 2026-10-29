from rest_framework import serializers
from accounts.models import User
from accounts.utils.validators import validate_iran_phone


class ResetPasswordSerializer(serializers.Serializer):
    phone = serializers.CharField(validators=[validate_iran_phone])
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True, min_length=8)

    def validate(self, attrs):
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError(
                {"password_confirm": "Passwords do not match."}
            )

        if not User.objects.filter(phone_number=attrs["phone"]).exists():
            raise serializers.ValidationError(
                {"phone": "User with this phone does not exist."}
            )

        return attrs

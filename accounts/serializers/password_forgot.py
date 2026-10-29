from rest_framework import serializers
from accounts.models import User
from accounts.utils.validators import validate_iran_phone


class ForgotPasswordSerializer(serializers.Serializer):
    phone = serializers.CharField(validators=[validate_iran_phone])

    def validate_phone(self, value):
        if not User.objects.filter(phone_number=value).exists():
            raise serializers.ValidationError("User with this phone does not exist.")
        return value

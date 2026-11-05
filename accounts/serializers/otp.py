from rest_framework import serializers
from accounts.utils.validators import validate_iran_phone


class SendOTPSerializer(serializers.Serializer):
    phone = serializers.CharField(validators=[validate_iran_phone])
    captcha_key = serializers.CharField(
        write_only=True,
        trim_whitespace=True,
    )
    captcha_value = serializers.CharField(
        write_only=True,
        trim_whitespace=True,
    )

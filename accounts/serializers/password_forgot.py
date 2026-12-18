from rest_framework import serializers
from accounts.utils.validators import validate_iran_phone


class ForgotPasswordSerializer(serializers.Serializer):
    phone = serializers.CharField(validators=[validate_iran_phone])
    captcha_key = serializers.CharField(
        write_only=True,
        trim_whitespace=True,
        required=False,
        allow_blank=True,
    )
    captcha_value = serializers.CharField(
        write_only=True,
        trim_whitespace=True,
        required=False,
        allow_blank=True,
    )
    captcha_token = serializers.CharField(
        write_only=True,
        trim_whitespace=True,
        required=False,
        allow_blank=True,
    )

    def validate(self, data):
        has_local = bool(data.get("captcha_key") and data.get("captcha_value"))
        has_token = bool(data.get("captcha_token"))
        if not (has_local or has_token):
            raise serializers.ValidationError(
                {"captcha": "A CAPTCHA challenge is required."}
            )
        return data

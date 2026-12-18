from rest_framework import serializers


class MessageResponseSerializer(serializers.Serializer):
    message = serializers.CharField()


class LoginResponseSerializer(serializers.Serializer):
    message = serializers.CharField()
    access = serializers.CharField()

class RegisterResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    phone_number = serializers.CharField()
    display_name = serializers.CharField()
    message = serializers.CharField()


class CaptchaResponseSerializer(serializers.Serializer):
    provider = serializers.ChoiceField(choices=["local", "turnstile"])
    # Local provider fields
    captcha_key = serializers.CharField(required=False)
    captcha_image = serializers.URLField(required=False)
    # External provider fields
    site_key = serializers.CharField(required=False)


class TokenRefreshResponseSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()


class PasswordChangeOtpResponseSerializer(serializers.Serializer):
    message = serializers.CharField()
    phone = serializers.CharField(required=False)

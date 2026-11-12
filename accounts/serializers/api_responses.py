from rest_framework import serializers


class MessageResponseSerializer(serializers.Serializer):
    message = serializers.CharField()


class LoginResponseSerializer(serializers.Serializer):
    message = serializers.CharField()
    access = serializers.CharField()
    refresh = serializers.CharField()


class RegisterResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    phone_number = serializers.CharField()
    display_name = serializers.CharField()
    message = serializers.CharField()


class CaptchaResponseSerializer(serializers.Serializer):
    captcha_key = serializers.CharField()
    captcha_image = serializers.URLField()


class TokenRefreshResponseSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField(required=False)


class PasswordChangeOtpResponseSerializer(serializers.Serializer):
    message = serializers.CharField()
    phone = serializers.CharField(required=False)

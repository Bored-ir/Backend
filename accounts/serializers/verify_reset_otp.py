from rest_framework import serializers
from accounts.utils.validators import validate_iran_phone


class VerifyResetOTPSerializer(serializers.Serializer):
    phone = serializers.CharField(validators=[validate_iran_phone])
    otp = serializers.CharField(max_length=6)

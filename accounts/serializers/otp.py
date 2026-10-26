from rest_framework import serializers
from accounts.utils.validators import validate_iran_phone


class SendOTPSerializer(serializers.Serializer):
    phone = serializers.CharField(validators=[validate_iran_phone])

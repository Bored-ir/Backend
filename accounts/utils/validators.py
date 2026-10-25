from rest_framework import serializers


def validate_iran_phone(value):
    if not value.startswith("09") or len(value) != 11:
        raise serializers.ValidationError(
            "Phone number must be an 11-digit Iranian phone number starting with 09"
        )
    return value

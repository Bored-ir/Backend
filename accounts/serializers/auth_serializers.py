from django.contrib.auth import authenticate
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import User


class LoginSerializer(serializers.Serializer):
    """
    Serializer for user login with phone_number and password.
    Returns JWT access and refresh tokens along with user information.
    """

    phone_number = serializers.CharField(
        write_only=True,
        required=True,
        error_messages={
            "required": "Phone number is required.",
            "blank": "Phone number cannot be blank.",
        },
    )
    password = serializers.CharField(
        write_only=True,
        required=True,
        error_messages={
            "required": "Password is required.",
            "blank": "Password cannot be blank.",
        },
    )

    access = serializers.CharField(read_only=True)
    refresh = serializers.CharField(read_only=True)
    user = serializers.SerializerMethodField(read_only=True)

    def get_user(self, obj):
        """Return basic user information without sensitive fields."""
        user = obj.get("user")
        if user:
            return {
                "id": user.id,
                "phone_number": user.phone_number,
                "display_name": user.display_name,
                "email": user.email,
            }
        return None

    def validate(self, attrs):
        """
        Validate phone_number and password, then authenticate the user.
        """
        phone_number = attrs.get("phone_number", "").strip()
        password = attrs.get("password", "")

        if not phone_number:
            raise serializers.ValidationError(
                {"phone_number": "Phone number cannot be empty."}
            )

        if not password:
            raise serializers.ValidationError(
                {"password": "Password cannot be empty."}
            )

        # Authenticate using phone_number as the USERNAME_FIELD
        user = authenticate(username=phone_number, password=password)

        if not user:
            raise serializers.ValidationError(
                {
                    "non_field_errors": (
                        "Invalid phone number or password. Please try again."
                    )
                }
            )

        if not user.is_active:
            raise serializers.ValidationError(
                {"non_field_errors": "This user account is inactive."}
            )

        # Generate JWT tokens
        refresh = RefreshToken.for_user(user)

        return {
            "access": str(refresh.access_token),
            "refresh": str(refresh),
            "user": user,
        }


class RefreshTokenSerializer(serializers.Serializer):
    """
    Serializer for refreshing JWT access token using a refresh token.
    Accepts a refresh token and returns a new access token.
    """

    refresh = serializers.CharField(
        write_only=True,
        required=True,
        error_messages={
            "required": "Refresh token is required.",
            "blank": "Refresh token cannot be blank.",
        },
    )
    access = serializers.CharField(read_only=True)

    def validate(self, attrs):
        """
        Validate the refresh token and generate a new access token.
        """
        refresh_token_str = attrs.get("refresh", "").strip()

        if not refresh_token_str:
            raise serializers.ValidationError(
                {"refresh": "Refresh token cannot be empty."}
            )

        try:
            refresh = RefreshToken(refresh_token_str)
            return {
                "access": str(refresh.access_token),
            }
        except TokenError:
            raise serializers.ValidationError(
                {
                    "non_field_errors": (
                        "Invalid or expired refresh token. Please login again."
                    )
                }
            )
        except InvalidToken:
            raise serializers.ValidationError(
                {
                    "non_field_errors": (
                        "Invalid refresh token. Please login again."
                    )
                }
            )

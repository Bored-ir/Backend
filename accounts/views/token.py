from rest_framework_simplejwt.serializers import TokenVerifySerializer
from rest_framework_simplejwt.views import TokenRefreshView, TokenVerifyView
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework_simplejwt.serializers import TokenRefreshSerializer

from accounts.serializers.api_responses import TokenRefreshResponseSerializer


class CustomTokenRefreshView(TokenRefreshView):
    @extend_schema(
        tags=["Auth"],
        summary="Refresh access token",
        description="Exchanges a valid refresh JWT for a new access token and a rotated refresh token. The submitted refresh token is blacklisted.",
        request=TokenRefreshSerializer,
        responses={
            200: TokenRefreshResponseSerializer,
            401: OpenApiResponse(description="Refresh token is invalid or expired."),
        },
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class CustomTokenVerifyView(TokenVerifyView):
    @extend_schema(
        tags=["Auth"],
        summary="Verify a JWT",
        description="Validates a submitted access or refresh JWT. A valid token returns an empty object.",
        request=TokenVerifySerializer,
        responses={
            200: OpenApiResponse(description="Token is valid."),
            401: OpenApiResponse(description="Token is invalid or expired."),
        },
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)

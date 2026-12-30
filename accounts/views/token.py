
from django.conf import settings

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny

from rest_framework_simplejwt.serializers import (
    TokenRefreshSerializer,
    TokenVerifySerializer,
)
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError

from drf_spectacular.utils import extend_schema, OpenApiResponse


class CustomTokenRefreshView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        tags=["Auth"],
        summary="Refresh access token",
        description=(
            "Reads the refresh JWT from the HttpOnly cookie, "
            "validates it, and returns a new access token. "
            "Rotates the refresh cookie when rotation is enabled."
        ),
        request=None,
        responses={
            200: OpenApiResponse(
                description="Access token refreshed successfully."
            ),
            401: OpenApiResponse(
                description="Refresh cookie is missing, expired, or invalid."
            ),
        },
    )
    def post(self, request, *args, **kwargs):
        cookie_name = settings.JWT_REFRESH_COOKIE_NAME

        refresh_token = request.COOKIES.get(cookie_name)

        if not refresh_token:
            return Response(
                {"detail": "Refresh token is missing."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        serializer = TokenRefreshSerializer(
            data={"refresh": refresh_token}
        )

        try:
            serializer.is_valid(raise_exception=True)

        except (InvalidToken, TokenError):
            response = Response(
                {"detail": "Refresh token is invalid or expired."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

            response.delete_cookie(
                key=cookie_name,
                path=settings.JWT_REFRESH_COOKIE_PATH,
                samesite=settings.JWT_COOKIE_SAMESITE,
            )

            return response

        tokens = serializer.validated_data

        response = Response(
            {"access": tokens["access"]},
            status=status.HTTP_200_OK,
        )

        new_refresh = tokens.get("refresh")

        if new_refresh:
            response.set_cookie(
                key=cookie_name,
                value=new_refresh,
                httponly=True,
                secure=settings.JWT_COOKIE_SECURE,
                samesite=settings.JWT_COOKIE_SAMESITE,
                path=settings.JWT_REFRESH_COOKIE_PATH,
                max_age=settings.JWT_REFRESH_COOKIE_MAX_AGE,
            )

        return response


class CustomTokenVerifyView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        tags=["Auth"],
        summary="Verify access token",
        description="Checks whether the supplied JWT is valid.",
        request=TokenVerifySerializer,
        responses={
            200: OpenApiResponse(description="Token is valid."),
            401: OpenApiResponse(description="Token is invalid or expired."),
        },
    )
    def post(self, request, *args, **kwargs):
        serializer = TokenVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        return Response(status=status.HTTP_200_OK)

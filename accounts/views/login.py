
from django.conf import settings

from rest_framework import status
from rest_framework.generics import GenericAPIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from rest_framework_simplejwt.tokens import RefreshToken

from drf_spectacular.utils import OpenApiResponse, extend_schema

from accounts.serializers.login import LoginSerializer
from accounts.serializers.api_responses import LoginResponseSerializer


class LoginView(GenericAPIView):
    permission_classes = [AllowAny]
    serializer_class = LoginSerializer

    @extend_schema(
        tags=["Auth"],
        summary="Log in",
        description=(
            "Authenticates using phone number and password. "
            "Returns an access JWT in the response body and stores "
            "the refresh JWT in a Secure, HttpOnly cookie."
        ),
        request=LoginSerializer,
        responses={
            200: OpenApiResponse(
                response=LoginResponseSerializer,
                description=(
                    "Login successful. Access token is returned "
                    "in the response body and refresh token is "
                    "stored in an HttpOnly cookie."
                ),
            ),
            400: OpenApiResponse(
                description="Invalid credentials or disabled account."
            ),
        },
    )
    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = serializer.validated_data["user"]

        refresh = RefreshToken.for_user(user)

        response = Response(
            {
                "message": "Login successful.",
                "access": str(refresh.access_token),
            },
            status=status.HTTP_200_OK,
        )

        response.set_cookie(
            key=settings.JWT_REFRESH_COOKIE_NAME,
            value=str(refresh),
            httponly=True,
            secure=settings.JWT_COOKIE_SECURE,
            samesite=settings.JWT_COOKIE_SAMESITE,
            path=settings.JWT_REFRESH_COOKIE_PATH,
            max_age=settings.JWT_REFRESH_COOKIE_MAX_AGE,
        )

        return response

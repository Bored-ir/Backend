
from django.conf import settings

from rest_framework.generics import GenericAPIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny

from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError

from drf_spectacular.utils import OpenApiResponse, extend_schema

from accounts.serializers.api_responses import MessageResponseSerializer


class LogoutView(GenericAPIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        tags=["Auth"],
        summary="Log out",
        description=(
            "Blacklists the refresh JWT from the HttpOnly cookie "
            "and clears the cookie. Does not require an access token."
        ),
        request=None,
        responses={
            200: MessageResponseSerializer,
        },
    )
    def post(self, request, *args, **kwargs):
        refresh_token = request.COOKIES.get(
            settings.JWT_REFRESH_COOKIE_NAME
        )

        if refresh_token:
            try:
                token = RefreshToken(refresh_token)
                token.blacklist()

            except TokenError:
                # Invalid, expired, or already-blacklisted token.
                pass

        response = Response(
            {"message": "Logout successful."},
            status=status.HTTP_200_OK,
        )

        response.delete_cookie(
            key=settings.JWT_REFRESH_COOKIE_NAME,
            path=settings.JWT_REFRESH_COOKIE_PATH,
            samesite=settings.JWT_COOKIE_SAMESITE,
        )

        return response

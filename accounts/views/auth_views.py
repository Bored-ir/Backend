from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from accounts.serializers.auth_serializers import LoginSerializer, RefreshTokenSerializer


@extend_schema(
    tags=["Authentication"],
    summary="User login with phone number and password",
    description=(
        "Authenticate user with phone number and password. "
        "Returns JWT access and refresh tokens along with user information."
    ),
    request=LoginSerializer,
    responses={
        200: OpenApiResponse(
            description="Login successful. Returns access and refresh tokens.",
            response=LoginSerializer,
        ),
        400: OpenApiResponse(
            description="Invalid input data or missing required fields.",
        ),
        401: OpenApiResponse(
            description="Invalid phone number or password.",
        ),
    },
)
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def login(request):
    """
    User login endpoint.

    Accepts phone_number and password, validates credentials,
    and returns JWT tokens if authentication is successful.
    """
    serializer = LoginSerializer(data=request.data)

    if serializer.is_valid():
        return Response(serializer.data, status=status.HTTP_200_OK)

    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@extend_schema(
    tags=["Authentication"],
    summary="Refresh access token",
    description=(
        "Generate a new access token using a valid refresh token. "
        "This endpoint allows users to obtain a new access token without re-logging in."
    ),
    request=RefreshTokenSerializer,
    responses={
        200: OpenApiResponse(
            description="Access token refreshed successfully. Returns new access token.",
            response=RefreshTokenSerializer,
        ),
        400: OpenApiResponse(
            description="Invalid input data or missing refresh token.",
        ),
        401: OpenApiResponse(
            description="Invalid or expired refresh token.",
        ),
    },
)
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def refresh_token(request):
    """
    Refresh access token endpoint.

    Accepts a refresh token and returns a new access token.
    Use this when your access token expires.
    """
    serializer = RefreshTokenSerializer(data=request.data)

    if serializer.is_valid():
        return Response(serializer.data, status=status.HTTP_200_OK)

    return Response(serializer.errors, status=status.HTTP_401_UNAUTHORIZED)

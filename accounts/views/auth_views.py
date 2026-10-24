from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from accounts.serializers.auth_serializers import LoginSerializer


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

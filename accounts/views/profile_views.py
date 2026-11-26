from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.models import Profile
from accounts.serializers import (
    ProfileSerializer,
    ProfileUpdateSerializer,
)
from accounts.services.profile_service import ProfileService


@extend_schema(
    tags=["Profile"],
    summary="Get current user profile",
    description=(
        "Return the authenticated user's profile, including URLs for "
        "downloading the avatar and resume."
    ),
    responses={
        200: ProfileSerializer,
        401: OpenApiResponse(description="Authentication required."),
        404: OpenApiResponse(description="Profile not found."),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_profile(request):
    try:
        profile = ProfileService.get_profile(request.user)

        serializer = ProfileSerializer(
            profile,
            context={"request": request},
        )

        return Response(serializer.data, status=status.HTTP_200_OK)

    except Profile.DoesNotExist:
        return Response(
            {"detail": "Profile not found for this user."},
            status=status.HTTP_404_NOT_FOUND,
        )


@extend_schema(
    tags=["Profile"],
    summary="Update current user profile",
    description=(
        "Partially update the display name, bio, skills, or theme preference. "
        "Theme preferences use theme_1, theme_2, or theme_3 with light or dark mode."
    ),
    request=ProfileUpdateSerializer,
    responses={
        200: ProfileSerializer,
        400: OpenApiResponse(description="Invalid profile data."),
        401: OpenApiResponse(description="Authentication required."),
        404: OpenApiResponse(description="Profile not found."),
    },
)
@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def update_profile(request):
    serializer = ProfileUpdateSerializer(data=request.data)

    if not serializer.is_valid():
        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        profile = ProfileService.update_profile(
            request.user,
            serializer.validated_data,
        )

        return Response(
            ProfileSerializer(
                profile,
                context={"request": request},
            ).data,
            status=status.HTTP_200_OK,
        )

    except Profile.DoesNotExist:
        return Response(
            {"detail": "Profile not found for this user."},
            status=status.HTTP_404_NOT_FOUND,
        )

    except ValueError as exc:
        return Response(
            {"detail": str(exc)},
            status=status.HTTP_400_BAD_REQUEST,
        )

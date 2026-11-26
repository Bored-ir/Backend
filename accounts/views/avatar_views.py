from io import BytesIO

from django.http import FileResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiRequest,
    OpenApiResponse,
    extend_schema,
)
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    parser_classes,
    permission_classes,
)
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.models import Profile
from accounts.serializers import (
    AvatarResponseSerializer,
    AvatarUpdateSerializer,
)
from accounts.services.profile_service import ProfileService


@extend_schema(
    methods=["PUT"],
    tags=["Avatar"],
    summary="Update current user avatar",
    description=(
        "Upload an avatar image for the authenticated user. "
        "Supported formats: JPEG, PNG, GIF, WEBP. Maximum size: 5MB."
    ),
    request=OpenApiRequest(
        request=AvatarUpdateSerializer,
        encoding={"image": {"contentType": "image/*"}},
    ),
    responses={
        200: AvatarResponseSerializer,
        400: OpenApiResponse(description="Invalid image file."),
        401: OpenApiResponse(description="Authentication required."),
        404: OpenApiResponse(description="Profile not found."),
    },
)
@extend_schema(
    methods=["DELETE"],
    tags=["Avatar"],
    summary="Delete current user avatar",
    description="Delete the authenticated user's avatar. No request body; returns an empty 204 response.",
    request=None,
    responses={
        204: OpenApiResponse(description="Avatar deleted; response has no body."),
        401: OpenApiResponse(description="Authentication required."),
        404: OpenApiResponse(description="Profile not found."),
    },
)
@api_view(["PUT", "DELETE"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def update_avatar(request):
    if request.method == "DELETE":
        try:
            ProfileService.delete_avatar(request.user)
            return Response(status=status.HTTP_204_NO_CONTENT)
        except Profile.DoesNotExist:
            return Response(
                {"detail": "Profile not found for this user."},
                status=status.HTTP_404_NOT_FOUND,
            )

    serializer = AvatarUpdateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    try:
        profile = ProfileService.update_avatar_from_file(
            request.user,
            serializer.validated_data["image"],
        )

        return Response(
            {
                "detail": "Avatar updated successfully.",
                "filename": profile.avatar.name.rsplit("/", 1)[-1],
            },
            status=status.HTTP_200_OK,
        )

    except ValueError as exc:
        return Response(
            {"detail": str(exc)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    except Profile.DoesNotExist:
        return Response(
            {"detail": "Profile not found for this user."},
            status=status.HTTP_404_NOT_FOUND,
        )


@extend_schema(
    tags=["Avatar"],
    summary="Get current user avatar image",
    description=(
        "Returns the actual image file for the authenticated user. "
        "The response is binary image data, not JSON."
    ),
    responses={
        200: OpenApiResponse(
            response=OpenApiTypes.BINARY,
            description="Avatar image file.",
        ),
        401: OpenApiResponse(description="Authentication required."),
        404: OpenApiResponse(description="Avatar or profile not found."),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_avatar_file(request):
    try:
        profile = ProfileService.get_profile(request.user)
        file_data = ProfileService.get_avatar_file(profile)

        if file_data is None:
            return Response(
                {"detail": "Avatar file not found for this user."},
                status=status.HTTP_404_NOT_FOUND,
            )

        response = FileResponse(
            BytesIO(file_data["content"]),
            content_type=file_data["content_type"],
            as_attachment=False,
            filename=file_data["filename"],
        )
        response["Cache-Control"] = "private, no-store"
        return response

    except Profile.DoesNotExist:
        return Response(
            {"detail": "Profile not found for this user."},
            status=status.HTTP_404_NOT_FOUND,
        )

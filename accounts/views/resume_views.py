from io import BytesIO

from django.http import FileResponse
from drf_spectacular.utils import (
    OpenApiResponse,
    OpenApiTypes,
    extend_schema,
)
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    parser_classes,
    permission_classes,
)
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.models import Profile
from accounts.serializers import (
    ResumeResponseSerializer,
    ResumeUpdateSerializer,
)
from accounts.services.profile_service import ProfileService


@extend_schema(
    methods=["PUT"],
    tags=["Resume"],
    summary="Update current user resume",
    description=(
        "Choose a PDF, DOC, or DOCX file from your computer. "
        "Maximum size: 10MB. Only the resume field is updated."
    ),
    request=ResumeUpdateSerializer,
    responses={
        200: ResumeResponseSerializer,
        400: OpenApiResponse(description="Invalid resume file."),
        401: OpenApiResponse(description="Authentication required."),
        404: OpenApiResponse(description="Profile not found."),
    },
)
@extend_schema(
    methods=["DELETE"],
    tags=["Resume"],
    summary="Delete current user resume",
    description="Delete the authenticated user's resume. No request body; returns an empty 204 response.",
    request=None,
    responses={
        204: OpenApiResponse(description="Resume deleted; response has no body."),
        401: OpenApiResponse(description="Authentication required."),
        404: OpenApiResponse(description="Profile not found."),
    },
)
@api_view(["PUT", "DELETE"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser])
def update_resume(request):
    if request.method == "DELETE":
        try:
            ProfileService.delete_resume(request.user)
            return Response(status=status.HTTP_204_NO_CONTENT)
        except Profile.DoesNotExist:
            return Response(
                {"detail": "Profile not found for this user."},
                status=status.HTTP_404_NOT_FOUND,
            )

    serializer = ResumeUpdateSerializer(data=request.data)

    if not serializer.is_valid():
        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        profile = ProfileService.update_resume(
            request.user,
            serializer.validated_data["resume"],
        )

        return Response(
            {
                "detail": "Resume updated successfully.",
                "filename": profile.resume.name.rsplit("/", 1)[-1],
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
    tags=["Resume"],
    summary="Download current user resume",
    description="Download the authenticated user's resume document.",
    responses={
        200: OpenApiResponse(
            response=OpenApiTypes.BINARY,
            description="Resume document.",
        ),
        401: OpenApiResponse(description="Authentication required."),
        404: OpenApiResponse(description="Resume or profile not found."),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_resume_file(request):
    try:
        profile = ProfileService.get_profile(request.user)
        file_data = ProfileService.get_resume_file(profile)

        if file_data is None:
            return Response(
                {"detail": "Resume file not found for this user."},
                status=status.HTTP_404_NOT_FOUND,
            )

        return FileResponse(
            BytesIO(file_data["content"]),
            content_type=file_data["content_type"],
            as_attachment=True,
            filename=file_data["filename"],
        )

    except Profile.DoesNotExist:
        return Response(
            {"detail": "Profile not found for this user."},
            status=status.HTTP_404_NOT_FOUND,
        )

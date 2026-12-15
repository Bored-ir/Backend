from django.shortcuts import get_object_or_404
from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..models import Retrospective, RetrospectiveEntry, RetrospectiveList
from ..serializers.list_serializers import (
    RetrospectiveListCreateSerializer,
    RetrospectiveListSerializer,
    RetrospectiveListUpdateSerializer,
)
from ..services.retrospective_service import RetrospectiveService
from ..services.retrospective_cache import RetrospectiveCache


def _retrospective_lists(request, retrospective_id, list_id=None):
    retrospective = get_object_or_404(
        Retrospective.objects.select_related("board"), pk=retrospective_id
    )
    _, member, admin = RetrospectiveService.get_board_context(
        request.user, retrospective.board_id
    )
    if not member:
        return Response({"detail": "You do not have access to this board."}, status=403)
    if not RetrospectiveService.can_view(retrospective, admin):
        return Response({"detail": "This retrospective is not visible yet."}, status=404)
    if request.method == "PATCH":
        is_list_manager = retrospective.list_managers.filter(pk=request.user.pk).exists()
        if not admin and not is_list_manager:
            return Response(
                {"detail": "Only board admins and assigned list managers can rename lists."},
                status=403,
            )
        if not admin and not retrospective.is_editable:
            return Response({"detail": "This retrospective is read-only for members."}, status=403)
        item = get_object_or_404(RetrospectiveList, pk=list_id, retrospective=retrospective)
        serializer = RetrospectiveListUpdateSerializer(
            item, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        item = serializer.save()
        transaction.on_commit(
            lambda: RetrospectiveCache.invalidate_board(retrospective.board_id)
        )
        return Response(RetrospectiveListSerializer(item, context={"request": request}).data)

    is_list_manager = retrospective.list_managers.filter(pk=request.user.pk).exists()
    if not admin and not is_list_manager:
        return Response(
            {"detail": "You cannot manage lists for this retrospective."}, status=403
        )
    if not admin and not retrospective.is_editable:
        return Response({"detail": "This retrospective is read-only for members."}, status=403)

    if request.method == "POST" and list_id is None:
        serializer = RetrospectiveListCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        name = serializer.validated_data["name"].strip()
        if retrospective.lists.filter(name__iexact=name).exists():
            return Response(
                {"name": ["A list with this name already exists in this retrospective."]},
                status=400,
            )
        with transaction.atomic():
            initial_comment = serializer.validated_data.pop("initial_comment")
            item = RetrospectiveList.objects.create(
                retrospective=retrospective,
                **serializer.validated_data,
            )
            RetrospectiveEntry.objects.create(
                retrospective_list=item,
                content=initial_comment,
                created_by_user=request.user,
                status=(
                    RetrospectiveEntry.Status.ACCEPTED
                    if admin
                    else RetrospectiveEntry.Status.PENDING
                ),
                published_by_user=request.user if admin else None,
                published_at=timezone.now() if admin else None,
                position=0,
                is_initial=True,
            )
        transaction.on_commit(
            lambda: RetrospectiveCache.invalidate_board(retrospective.board_id)
        )
        return Response(
            RetrospectiveListSerializer(item, context={"request": request}).data,
            status=201,
        )

    if request.method != "DELETE" or list_id is None:
        return Response({"detail": "Provide a list ID in the URL."}, status=400)
    item = get_object_or_404(RetrospectiveList, pk=list_id, retrospective=retrospective)
    item.delete()
    transaction.on_commit(
        lambda: RetrospectiveCache.invalidate_board(retrospective.board_id)
    )
    return Response(status=204)


@extend_schema(
    operation_id="retrospective_lists_create",
    tags=["Retrospectives"],
    summary="Create a retrospective list",
    description=("POST /api/retrospectives/{retrospective_id}/lists/. Available to board admins and assigned list managers. List names must be unique within the retrospective."),
    request=RetrospectiveListCreateSerializer,
    responses={
        201: RetrospectiveListSerializer,
        400: OpenApiResponse(description="Invalid list fields or a duplicate list name."),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="User cannot manage lists for this retrospective."),
        404: OpenApiResponse(description="Retrospective not found or not visible."),
    },
    examples=[
        OpenApiExample("Create list with its first comment", value={"name": "Went well", "description": "Things the team should keep doing.", "position": 0, "initial_comment": "Pairing helped us find issues sooner."}, request_only=True),
        OpenApiExample("List created", value={"id": 8, "retrospective": 4, "name": "Went well", "description": "Things the team should keep doing.", "position": 0, "is_archived": False, "entries": [{"id": 21, "retrospective_list": 8, "content": "Pairing helped us find issues sooner.", "created_by": 14, "can_delete": True, "is_anonymous": False, "is_visible": True, "is_initial": True, "status": "accepted", "position": 0, "created_at": "2026-11-20T10:05:00Z", "published_by": {"id": 14, "display_name": "Board Admin"}, "published_at": "2026-11-20T10:05:00Z", "reactions": {"like": 0, "dislike": 0}, "reaction_users": {"like": [], "dislike": []}}], "created_at": "2026-11-20T10:00:00Z"}, response_only=True, status_codes=["201"]),
        OpenApiExample("Duplicate list name", value={"name": ["A list with this name already exists in this retrospective."]}, response_only=True, status_codes=["400"]),
    ],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_retrospective_list(request, retrospective_id):
    return _retrospective_lists(request, retrospective_id)


@extend_schema(
    methods=["PATCH"],
    operation_id="retrospective_lists_update",
    tags=["Retrospectives"],
    summary="Rename a retrospective list",
    description="PATCH /api/retrospectives/{retrospective_id}/lists/{list_id}/. Available to board admins and assigned list managers while the retrospective is editable. Send the new list name.",
    request=RetrospectiveListUpdateSerializer,
    responses={
        200: RetrospectiveListSerializer,
        400: OpenApiResponse(description="Invalid or duplicate list name."),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="User cannot rename lists for this retrospective."),
        404: OpenApiResponse(description="Retrospective or list not found, or retrospective not visible."),
    },
    examples=[
        OpenApiExample("Rename list", value={"name": "What to improve"}, request_only=True),
    ],
)
@extend_schema(
    methods=["DELETE"],
    operation_id="retrospective_lists_delete",
    tags=["Retrospectives"],
    summary="Delete a retrospective list",
    description=("DELETE /api/retrospectives/{retrospective_id}/lists/{list_id}/. Available to board admins and assigned list managers. No request body; returns an empty 204 response."),
    request=None,
    responses={
        204: OpenApiResponse(description="List deleted; response has no body."),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="User cannot manage lists for this retrospective."),
        404: OpenApiResponse(description="Retrospective or list not found, or retrospective not visible."),
    },
)
@api_view(["PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def delete_retrospective_list(request, retrospective_id, list_id):
    return _retrospective_lists(request, retrospective_id, list_id)

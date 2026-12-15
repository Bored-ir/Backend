from django.shortcuts import get_object_or_404
from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..models import (
    RetrospectiveEntry,
    RetrospectiveList,
    RetrospectiveReaction,
)
from ..serializers.entry_serializers import (
    EntryReactionRequestSerializer,
    ReorderEntriesRequestSerializer,
    RetrospectiveEntrySerializer,
    ReviewEntryRequestSerializer,
)
from ..services.retrospective_service import RetrospectiveService
from ..services.retrospective_cache import RetrospectiveCache


@extend_schema(
    tags=["Retrospectives"],
    summary="Add a comment to a retrospective list",
    description=(
        "POST /api/retrospectives/lists/{list_id}/entries/. Any board member "
        "can add a comment after the retrospective is published. Member comments "
        "start as pending; comments made by board admins are accepted immediately."
    ),
    request=RetrospectiveEntrySerializer,
    responses={
        201: RetrospectiveEntrySerializer,
        400: OpenApiResponse(description="Comment content or position is invalid."),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="User is not a member of the board."),
        404: OpenApiResponse(description="List not found or retrospective not visible."),
    },
    examples=[
        OpenApiExample(
            "Add a comment",
            value={"content": "Pairing helped us find issues sooner.", "position": 0, "is_anonymous": False},
            request_only=True,
        ),
        OpenApiExample(
            "Comment awaiting review",
            value={
                "id": 21,
                "retrospective_list": 8,
                "content": "Pairing helped us find issues sooner.",
                "created_by": 14,
                "can_delete": True,
                "is_anonymous": False,
                "is_visible": True,
                "is_initial": False,
                "status": "pending",
                "position": 0,
                "created_at": "2026-11-20T10:05:00Z",
                "published_by": None,
                "published_at": None,
                "reactions": {"like": 0, "dislike": 0},
                "reaction_users": {"like": [], "dislike": []},
            },
            response_only=True,
            status_codes=["201"],
        ),
        OpenApiExample(
            "Invalid comment",
            value={"content": ["This field may not be blank."]},
            response_only=True,
            status_codes=["400"],
        ),
    ],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def retrospective_entries(request, list_id):
    item = get_object_or_404(
        RetrospectiveList.objects.select_related("retrospective__board"), pk=list_id
    )
    retrospective = item.retrospective
    _, member, admin = RetrospectiveService.get_board_context(
        request.user, retrospective.board_id
    )
    if not member:
        return Response({"detail": "You do not have access to this board."}, status=403)
    if not RetrospectiveService.can_view(retrospective, admin):
        return Response({"detail": "This retrospective is not visible yet."}, status=404)
    if not admin and not retrospective.is_editable:
        return Response({"detail": "This retrospective is read-only for members."}, status=403)

    serializer = RetrospectiveEntrySerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    entry_status = (
        RetrospectiveEntry.Status.ACCEPTED
        if admin
        else RetrospectiveEntry.Status.PENDING
    )
    entry = serializer.save(
        retrospective_list=item,
        created_by_user=request.user,
        status=entry_status,
        published_by_user=request.user if admin else None,
        published_at=timezone.now() if admin else None,
    )
    transaction.on_commit(
        lambda: RetrospectiveCache.invalidate_board(retrospective.board_id)
    )
    return Response(
        RetrospectiveEntrySerializer(entry, context={"request": request}).data,
        status=201,
    )


@extend_schema(
    tags=["Retrospectives"],
    summary="Reorder comments in a retrospective list",
    description=(
        "POST /api/retrospectives/lists/{list_id}/entries/reorder/. Board admins "
        "and assigned list managers can submit every comment ID they can view "
        "in the desired order. Positions are rewritten from zero; pending "
        "comments remain hidden from list managers and are placed after visible ones."
    ),
    request=ReorderEntriesRequestSerializer,
    responses={
        200: RetrospectiveEntrySerializer(many=True),
        400: OpenApiResponse(description="IDs must include every comment in this list exactly once."),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="User cannot reorder comments in this list."),
        404: OpenApiResponse(description="List not found or retrospective not visible."),
    },
    examples=[
        OpenApiExample("Desired comment order", value={"entry_ids": [22, 21, 23]}, request_only=True),
        OpenApiExample("Comments reordered", value=[{"id": 22, "retrospective_list": 8, "content": "Pairing helped us find issues sooner.", "created_by": 14, "can_delete": False, "is_anonymous": False, "is_visible": True, "is_initial": False, "status": "accepted", "position": 0, "created_at": "2026-11-20T10:05:00Z", "published_by": {"id": 7, "display_name": "Board Admin"}, "published_at": "2026-11-20T10:05:00Z", "reactions": {"like": 0, "dislike": 0}, "reaction_users": {"like": [], "dislike": []}}, {"id": 21, "retrospective_list": 8, "content": "Daily standups were useful.", "created_by": 15, "can_delete": False, "is_anonymous": False, "is_visible": True, "is_initial": False, "status": "accepted", "position": 1, "created_at": "2026-11-20T10:06:00Z", "published_by": {"id": 7, "display_name": "Board Admin"}, "published_at": "2026-11-20T10:06:00Z", "reactions": {"like": 1, "dislike": 0}, "reaction_users": {"like": [{"id": 14, "display_name": "Member One"}], "dislike": []}}], response_only=True, status_codes=["200"]),
        OpenApiExample("Invalid order", value={"entry_ids": ["IDs must include every comment exactly once."]}, response_only=True, status_codes=["400"]),
    ],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def reorder_retrospective_entries(request, list_id):
    item = get_object_or_404(
        RetrospectiveList.objects.select_related("retrospective__board"), pk=list_id
    )
    retrospective = item.retrospective
    _, member, admin = RetrospectiveService.get_board_context(
        request.user, retrospective.board_id
    )
    if not member:
        return Response({"detail": "You do not have access to this board."}, status=403)
    if not RetrospectiveService.can_view(retrospective, admin):
        return Response({"detail": "This retrospective is not visible yet."}, status=404)
    is_list_manager = retrospective.list_managers.filter(pk=request.user.pk).exists()
    if not admin and (not retrospective.is_editable or not is_list_manager):
        return Response({"detail": "You cannot reorder comments in this list."}, status=403)

    serializer = ReorderEntriesRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    entry_ids = serializer.validated_data["entry_ids"]
    entries = list(
        item.entries.order_by("id")
        if admin
        else item.entries.filter(
            status=RetrospectiveEntry.Status.ACCEPTED, is_visible=True
        ).order_by("id")
    )
    if len(entry_ids) != len(set(entry_ids)) or set(entry_ids) != {entry.pk for entry in entries}:
        return Response(
            {"entry_ids": ["IDs must include every comment in this list exactly once."]},
            status=400,
        )
    entries_by_id = {entry.pk: entry for entry in entries}
    with transaction.atomic():
        for position, entry_id in enumerate(entry_ids):
            RetrospectiveEntry.objects.filter(pk=entry_id).update(position=position)
            entries_by_id[entry_id].position = position
        if not admin:
            pending_entries = item.entries.filter(
                status=RetrospectiveEntry.Status.PENDING
            ).order_by("position", "id")
            for position, entry in enumerate(pending_entries, start=len(entry_ids)):
                RetrospectiveEntry.objects.filter(pk=entry.pk).update(position=position)
    transaction.on_commit(
        lambda: RetrospectiveCache.invalidate_board(retrospective.board_id)
    )
    return Response(
        RetrospectiveEntrySerializer(
            [entries_by_id[entry_id] for entry_id in entry_ids],
            many=True,
            context={"request": request},
        ).data
    )


@extend_schema(
    tags=["Retrospectives"],
    summary="Accept or reject a comment",
    description=(
        "POST /api/retrospectives/entries/{entry_id}/review/. Board admins only. "
        "Send status to accept/reject a comment, and/or is_visible to show/hide an "
        "accepted comment. Only board admins can change comment visibility."
    ),
    request=ReviewEntryRequestSerializer,
    responses={
        200: RetrospectiveEntrySerializer,
        400: OpenApiResponse(description="Invalid review status or empty request."),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="Only board admins can review comments."),
        404: OpenApiResponse(description="Comment not found."),
    },
    examples=[
        OpenApiExample(
            "Accept comment",
            value={"status": "accepted"},
            request_only=True,
        ),
        OpenApiExample(
            "Hide an accepted comment",
            value={"is_visible": False},
            request_only=True,
        ),
        OpenApiExample(
            "Comment accepted",
            value={
                "id": 21,
                "retrospective_list": 8,
                "content": "Pairing helped us find issues sooner.",
                "created_by": 14,
                "can_delete": False,
                "is_anonymous": False,
                "is_visible": True,
                "is_initial": False,
                "status": "accepted",
                "position": 0,
                "created_at": "2026-11-20T10:05:00Z",
                "published_by": {"id": 7, "display_name": "Board Admin"},
                "published_at": "2026-11-20T11:05:00Z",
                "reactions": {"like": 0, "dislike": 0},
                "reaction_users": {"like": [], "dislike": []},
            },
            response_only=True,
            status_codes=["200"],
        ),
        OpenApiExample(
            "Invalid review decision",
            value={"status": ["Choose accepted or rejected."]},
            response_only=True,
            status_codes=["400"],
        ),
    ],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def review_entry(request, entry_id):
    entry = get_object_or_404(
        RetrospectiveEntry.objects.select_related(
            "retrospective_list__retrospective__board"
        ),
        pk=entry_id,
    )
    _, member, admin = RetrospectiveService.get_board_context(
        request.user, entry.retrospective_list.retrospective.board_id
    )
    if not member:
        return Response({"detail": "You do not have access to this board."}, status=403)
    if not admin:
        return Response({"detail": "Only board admins can review comments."}, status=403)

    serializer = ReviewEntryRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    changes = serializer.validated_data
    if "status" in changes:
        entry.status = changes["status"]
        if entry.status == RetrospectiveEntry.Status.ACCEPTED:
            entry.published_by_user = request.user
            entry.published_at = timezone.now()
            entry.is_visible = True
        else:
            entry.published_by_user = None
            entry.published_at = None
            entry.is_visible = False
    if "is_visible" in changes:
        if entry.status != RetrospectiveEntry.Status.ACCEPTED:
            return Response(
                {"is_visible": ["Only accepted comments can be made visible."]},
                status=400,
            )
        entry.is_visible = changes["is_visible"]
    entry.save(
        update_fields=["status", "published_by_user", "published_at", "is_visible"]
    )
    transaction.on_commit(
        lambda: RetrospectiveCache.invalidate_board(
            entry.retrospective_list.retrospective.board_id
        )
    )
    return Response(
        RetrospectiveEntrySerializer(entry, context={"request": request}).data
    )


@extend_schema(
    tags=["Retrospectives"],
    summary="Delete your own comment",
    description=(
        "DELETE /api/retrospectives/entries/{entry_id}/. Board members can "
        "delete comments they created, including anonymous comments."
    ),
    request=None,
    responses={
        204: OpenApiResponse(description="Comment deleted; response has no body."),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="Only the comment's author can delete it."),
        404: OpenApiResponse(description="Comment not found."),
    },
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_retrospective_entry(request, entry_id):
    entry = get_object_or_404(
        RetrospectiveEntry.objects.select_related(
            "retrospective_list__retrospective__board"
        ),
        pk=entry_id,
    )
    _, member, _ = RetrospectiveService.get_board_context(
        request.user, entry.retrospective_list.retrospective.board_id
    )
    if not member:
        return Response({"detail": "You do not have access to this board."}, status=403)
    if entry.created_by_user_id != request.user.pk:
        return Response({"detail": "Only the comment's author can delete it."}, status=403)
    board_id = entry.retrospective_list.retrospective.board_id
    entry.delete()
    transaction.on_commit(lambda: RetrospectiveCache.invalidate_board(board_id))
    return Response(status=204)


@extend_schema(
    methods=["POST"],
    tags=["Retrospectives"],
    summary="Like or dislike a comment",
    description=(
        "POST /api/retrospectives/entries/{entry_id}/reaction/. Board members "
        "can react to accepted comments. Sending another reaction replaces the "
        "user's previous reaction."
    ),
    request=EntryReactionRequestSerializer,
    responses={
        200: OpenApiResponse(description="Reaction recorded or updated."),
        400: OpenApiResponse(description="Reaction must be like or dislike."),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="User is not a member of the board."),
        404: OpenApiResponse(description="Comment not found, not visible, or not yet accepted."),
    },
    examples=[
        OpenApiExample("Like a comment", value={"reaction": "like"}, request_only=True),
        OpenApiExample(
            "Reaction saved",
            value={"entry_id": 21, "reaction": "like"},
            response_only=True,
            status_codes=["200"],
        ),
        OpenApiExample(
            "Invalid reaction",
            value={"reaction": ["Choose like or dislike."]},
            response_only=True,
            status_codes=["400"],
        ),
    ],
)
@extend_schema(
    methods=["DELETE"],
    tags=["Retrospectives"],
    summary="Remove your reaction from a comment",
    description=(
        "DELETE /api/retrospectives/entries/{entry_id}/reaction/. No request "
        "body; successful removal returns 204 with an empty response."
    ),
    request=None,
    responses={
        204: OpenApiResponse(description="Reaction removed; response has no body."),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="User is not a member of the board."),
        404: OpenApiResponse(description="Comment not found, not visible, or not yet accepted."),
    },
)
@api_view(["POST", "DELETE"])
@permission_classes([IsAuthenticated])
def entry_reaction(request, entry_id):
    entry = get_object_or_404(
        RetrospectiveEntry.objects.select_related(
            "retrospective_list__retrospective__board"
        ),
        pk=entry_id,
    )
    retrospective = entry.retrospective_list.retrospective
    _, member, admin = RetrospectiveService.get_board_context(
        request.user, retrospective.board_id
    )
    if not member:
        return Response({"detail": "You do not have access to this board."}, status=403)
    can_react = entry.status == RetrospectiveEntry.Status.ACCEPTED and (
        entry.is_visible or admin
    )
    if not RetrospectiveService.can_view(retrospective, admin) or not can_react:
        return Response(
            {"detail": "This comment is not available for reactions."}, status=404
        )
    if not admin and not retrospective.is_editable:
        return Response({"detail": "This retrospective is read-only for members."}, status=403)

    reaction = RetrospectiveReaction.objects.filter(
        entry=entry, user=request.user
    ).first()
    if request.method == "DELETE":
        if reaction:
            reaction.delete()
            transaction.on_commit(
                lambda: RetrospectiveCache.invalidate_board(retrospective.board_id)
            )
        return Response(status=204)

    kind = request.data.get("reaction")
    if kind not in (
        RetrospectiveReaction.ReactionType.LIKE,
        RetrospectiveReaction.ReactionType.DISLIKE,
    ):
        return Response({"reaction": ["Choose like or dislike."]}, status=400)
    reaction, _ = RetrospectiveReaction.objects.update_or_create(
        entry=entry,
        user=request.user,
        defaults={"reaction": kind},
    )
    transaction.on_commit(
        lambda: RetrospectiveCache.invalidate_board(retrospective.board_id)
    )
    return Response({"entry_id": entry.pk, "reaction": reaction.reaction})

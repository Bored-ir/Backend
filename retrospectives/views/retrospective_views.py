from django.shortcuts import get_object_or_404
from django.db import transaction
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..models import Retrospective
from ..serializers.retrospective_serializers import RetrospectiveSerializer
from ..services.retrospective_service import RetrospectiveService
from ..services.retrospective_cache import RetrospectiveCache
from boards.models import BoardMember

RETRO_RESPONSE_EXAMPLE = {
    "id": 4,
    "board": 3,
    "sprint_number": 2,
    "sprint_date": "2026-11-28",
    "title": "Sprint 2 retrospective",
    "summary": "",
    "is_visible": False,
    "is_editable": True,
    "created_by": 7,
    "list_manager_ids": [12],
    "lists": [],
    "created_at": "2026-11-20T10:00:00Z",
    "updated_at": "2026-11-20T10:00:00Z",
}


@extend_schema(
    methods=["GET"],
    tags=["Retrospectives"],
    summary="List retrospectives for a board",
    description=(
        "GET /api/retrospectives/boards/{board_id}/. Returns all retrospectives "
        "to board admins and only published retrospectives to other board members. "
        "No request body is required."
    ),
    responses={
        200: RetrospectiveSerializer(many=True),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="User is not a member of this board."),
        404: OpenApiResponse(description="Board not found."),
    },
    examples=[
        OpenApiExample(
            "Board retrospectives",
            value=[RETRO_RESPONSE_EXAMPLE],
            response_only=True,
            status_codes=["200"],
        ),
    ],
)
@extend_schema(
    methods=["POST"],
    tags=["Retrospectives"],
    summary="Create a retrospective for a board",
    description=(
        "POST /api/retrospectives/boards/{board_id}/. Admin only. "
        "sprint_number defaults to the board's current sprint; sprint_date "
        "defaults to the date calculated from the board sprint settings."
    ),
    request=RetrospectiveSerializer,
    responses={
        201: RetrospectiveSerializer,
        400: OpenApiResponse(description="Invalid fields or a list manager who is not a board member."),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="Only board admins can create retrospectives."),
        404: OpenApiResponse(description="Board not found."),
    },
    examples=[
        OpenApiExample(
            "Create retrospective",
            value={
                "sprint_number": 2,
                "sprint_date": "2026-11-28",
                "title": "Sprint 2 retrospective",
                "summary": "",
                "is_visible": False,
                "is_editable": True,
                "list_manager_ids": [12],
            },
            request_only=True,
        ),
        OpenApiExample(
            "Retrospective created",
            value=RETRO_RESPONSE_EXAMPLE,
            response_only=True,
            status_codes=["201"],
        ),
        OpenApiExample(
            "Invalid list manager",
            value={"list_manager_ids": ["Managers must be board members."]},
            response_only=True,
            status_codes=["400"],
        ),
    ],
)
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def retrospectives(request, board_id):
    board, member, admin = RetrospectiveService.get_board_context(request.user, board_id)
    if not member:
        return Response({"detail": "You do not have access to this board."}, status=403)

    if request.method == "GET":
        def load_retrospectives():
            retros = Retrospective.objects.filter(board=board)
            if not admin:
                retros = retros.filter(is_visible=True)
            return list(
                RetrospectiveSerializer(
                    retros.order_by("-sprint_number"),
                    many=True,
                    context={"request": request},
                ).data
            )

        return Response(
            RetrospectiveCache.get_board_retrospectives(
                board_id=board.pk,
                user_id=request.user.pk,
                is_admin=admin,
                loader=load_retrospectives,
            )
        )

    if not admin:
        return Response({"detail": "Only board admins can create retrospectives."}, status=403)

    data = request.data.copy()
    data.setdefault("sprint_number", board.current_sprint_number)
    serializer = RetrospectiveSerializer(data=data)
    serializer.is_valid(raise_exception=True)
    managers = serializer.validated_data.pop("list_managers", [])
    if any(
        not BoardMember.objects.filter(board=board, user=user).exists()
        and user.pk != board.owner_id
        for user in managers
    ):
        return Response({"list_manager_ids": ["Managers must be board members."]}, status=400)

    sprint_number = serializer.validated_data.get("sprint_number", board.current_sprint_number)
    sprint_date = serializer.validated_data.get("sprint_date")
    if sprint_date is None:
        sprint_date = RetrospectiveService.get_sprint_date(board, sprint_number)
    retrospective = serializer.save(board=board, user=request.user, sprint_date=sprint_date)
    retrospective.list_managers.set(managers)
    transaction.on_commit(lambda: RetrospectiveCache.invalidate_board(board.pk))
    return Response(RetrospectiveSerializer(retrospective).data, status=201)


@extend_schema(
    methods=["GET"],
    tags=["Retrospectives"],
    summary="Get a retrospective",
    description=(
        "GET /api/retrospectives/{retrospective_id}/. Board members can view "
        "published retrospectives; admins can also view unpublished ones. "
        "No request body is required."
    ),
    responses={
        200: RetrospectiveSerializer,
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="User is not a member of the board."),
        404: OpenApiResponse(description="Retrospective not found or not visible to this user."),
    },
    examples=[
        OpenApiExample(
            "Retrospective details",
            value=RETRO_RESPONSE_EXAMPLE,
            response_only=True,
            status_codes=["200"],
        ),
    ],
)
@extend_schema(
    methods=["PATCH"],
    tags=["Retrospectives"],
    summary="Publish a retrospective or manage its list managers",
    description=(
        "PATCH /api/retrospectives/{retrospective_id}/. Admin only. "
        "Send is_visible to publish or hide the retrospective, is_editable to "
        "allow or prevent non-admin changes, and/or list_manager_ids to replace "
        "its list managers."
    ),
    request=RetrospectiveSerializer,
    responses={
        200: RetrospectiveSerializer,
        400: OpenApiResponse(description="Invalid fields or a list manager who is not a board member."),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="Only board admins can manage retrospective settings."),
        404: OpenApiResponse(description="Retrospective not found or not visible to this user."),
    },
    examples=[
        OpenApiExample(
            "Publish retrospective",
            value={"is_visible": True, "is_editable": False, "list_manager_ids": [12]},
            request_only=True,
        ),
        OpenApiExample(
            "Retrospective updated",
            value={**RETRO_RESPONSE_EXAMPLE, "is_visible": True},
            response_only=True,
            status_codes=["200"],
        ),
        OpenApiExample(
            "Invalid list manager",
            value={"list_manager_ids": ["Managers must be board members."]},
            response_only=True,
            status_codes=["400"],
        ),
    ],
)
@extend_schema(
    methods=["DELETE"],
    tags=["Retrospectives"],
    summary="Delete a retrospective",
    description=(
        "DELETE /api/retrospectives/{retrospective_id}/. Board admins only. "
        "Deleting a retrospective also deletes its lists, comments, and reactions. "
        "No request body is required."
    ),
    request=None,
    responses={
        204: OpenApiResponse(description="Retrospective deleted."),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="Only board admins can delete retrospectives."),
        404: OpenApiResponse(description="Retrospective not found."),
    },
)
@api_view(["GET", "PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def retrospective_detail(request, retrospective_id):
    retrospective = get_object_or_404(
        Retrospective.objects.select_related("board"), pk=retrospective_id
    )
    board, member, admin = RetrospectiveService.get_board_context(
        request.user, retrospective.board_id
    )
    if not member:
        return Response({"detail": "You do not have access to this board."}, status=403)
    if request.method == "DELETE":
        if not admin:
            return Response(
                {"detail": "Only board admins can delete retrospectives."}, status=403
            )
        retrospective.delete()
        transaction.on_commit(
            lambda: RetrospectiveCache.invalidate_board(retrospective.board_id)
        )
        return Response(status=204)
    if not RetrospectiveService.can_view(retrospective, admin):
        return Response({"detail": "This retrospective is not visible yet."}, status=404)
    if request.method == "GET":
        return Response(
            RetrospectiveCache.get_retrospective(
                board_id=retrospective.board_id,
                retrospective_id=retrospective.pk,
                user_id=request.user.pk,
                is_admin=admin,
                loader=lambda: RetrospectiveSerializer(
                    retrospective, context={"request": request}
                ).data,
            )
        )
    if not admin:
        return Response(
            {"detail": "Only board admins can manage retrospective visibility."}, status=403
        )

    serializer = RetrospectiveSerializer(retrospective, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    managers = serializer.validated_data.get("list_managers")
    if managers is not None and any(
        not BoardMember.objects.filter(board=board, user=user).exists()
        and user.pk != board.owner_id
        for user in managers
    ):
        return Response({"list_manager_ids": ["Managers must be board members."]}, status=400)
    updated = serializer.save()
    transaction.on_commit(
        lambda: RetrospectiveCache.invalidate_board(retrospective.board_id)
    )
    return Response(RetrospectiveSerializer(updated, context={"request": request}).data)

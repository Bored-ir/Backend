from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from django.contrib.auth import get_user_model

from boards.models import Board, BoardActivity, BoardMember
from boards.serializers.activity_serializers import (
    BoardActivityPageSerializer,
    BoardActivitySerializer,
)


@extend_schema(
    tags=["Activity"],
    summary="List board activity",
    description="Returns the newest activity records for a board the user can access. Results are ordered newest first and paged with limit and offset.",
    parameters=[
        OpenApiParameter("limit", int, required=False, description="Number of records, from 1 to 100; defaults to 50."),
        OpenApiParameter("offset", int, required=False, description="Number of records to skip; defaults to 0."),
    ],
    responses={
        200: BoardActivityPageSerializer,
        400: OpenApiResponse(description="Invalid limit or offset."),
        403: OpenApiResponse(description="The user cannot access this board."),
        404: OpenApiResponse(description="Board not found."),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def board_activities(request, board_id):

    board = Board.objects.filter(pk=board_id).first()
    if board is None:
        return Response({"detail": "Board not found."}, status=404)
    if board.owner_id != request.user.pk and not BoardMember.objects.filter(
        board=board, user=request.user
    ).exists():
        return Response({"detail": "You do not have access to this board."}, status=403)

    try:
        limit = int(request.query_params.get("limit", 50))
        offset = int(request.query_params.get("offset", 0))
    except (TypeError, ValueError):
        return Response(
            {"detail": "Invalid limit or offset."},
            status=400,
        )

    if limit < 1 or limit > 100 or offset < 0:
        return Response(
            {
                "detail": "Limit must be between 1 and 100 and offset must be non-negative."
            },
            status=400,
        )

    activities = (
        BoardActivity.objects.filter(board=board)
        .select_related("actor")
        .order_by("-created_at", "-id")
    )

    total_count = activities.count()

    activities = list(activities[offset : offset + limit])
    member_ids = [activity.target_id for activity in activities if activity.target_type == "member" and activity.target_id]
    member_names = dict(get_user_model().objects.filter(pk__in=member_ids).values_list("pk", "display_name"))

    serializer = BoardActivitySerializer(
        activities,
        many=True,
        context={"member_names": member_names},
    )

    return Response(
        {
            "count": total_count,
            "limit": limit,
            "offset": offset,
            "results": serializer.data,
        }
    )

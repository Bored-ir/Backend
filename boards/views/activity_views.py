from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from boards.models import BoardActivity
from boards.services.board_service import BoardService
from boards.serializers.activity_serializers import (
    BoardActivitySerializer,
)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def board_activities(request, board_id):

    board = BoardService.get_accessible_board(
        user=request.user,
        board_id=board_id,
    )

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

    activities = activities[offset : offset + limit]

    serializer = BoardActivitySerializer(
        activities,
        many=True,
    )

    return Response(
        {
            "count": total_count,
            "limit": limit,
            "offset": offset,
            "results": serializer.data,
        }
    )

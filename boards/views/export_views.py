import re

from django.http import HttpResponse
from django.utils.text import slugify
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from boards.models import Board, BoardMember
from boards.services.board_export_service import (
    build_board_export,
    encode_board_export,
)
from boards.services.board_service import BoardService


def _parse_sprint(value, name):
    if not re.fullmatch(r"[1-9][0-9]*", value or ""):
        return None, Response(
            {name: "Must be a positive sprint number."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return int(value), None


@extend_schema(
    tags=["Boards"],
    summary="Download a board as JSON",
    description=(
        "Downloads board metadata and lists/cards grouped by sprint. "
        "Provide both inclusive start_sprint and end_sprint query parameters "
        "to select a sprint range; omit both to export sprints 1 through the "
        "board's current sprint. Cards without a sprint are included separately."
    ),
    parameters=[
        OpenApiParameter("start_sprint", int, required=False),
        OpenApiParameter("end_sprint", int, required=False),
    ],
    responses={
        200: OpenApiResponse(description="A downloadable JSON file."),
        400: OpenApiResponse(description="Invalid or incomplete sprint range."),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="The user cannot access this board."),
        404: OpenApiResponse(description="Board not found."),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def export_board_json(request, board_id):
    try:
        board = BoardService.get_accessible_board(request.user, board_id)
    except Board.DoesNotExist:
        return Response({"detail": "Board not found."}, status=status.HTTP_404_NOT_FOUND)

    start_value = request.query_params.get("start_sprint")
    end_value = request.query_params.get("end_sprint")
    if (start_value is None) != (end_value is None):
        return Response(
            {"detail": "Provide both start_sprint and end_sprint, or neither."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if start_value is None:
        start_sprint, end_sprint = 1, max(1, board.current_sprint_number)
    else:
        start_sprint, error = _parse_sprint(start_value, "start_sprint")
        if error:
            return error
        end_sprint, error = _parse_sprint(end_value, "end_sprint")
        if error:
            return error
        if start_sprint > end_sprint:
            return Response(
                {"detail": "start_sprint must be less than or equal to end_sprint."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if end_sprint > board.current_sprint_number:
            return Response(
                {"detail": "The selected sprint range cannot exceed the current sprint."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    include_activities = board.owner_id == request.user.pk or BoardMember.objects.filter(
        board=board, user=request.user
    ).exists()
    export_data = build_board_export(board, start_sprint, end_sprint, include_activities=include_activities)
    response = HttpResponse(
        encode_board_export(export_data),
        content_type="application/json; charset=utf-8",
    )
    filename = slugify(board.name) or f"board-{board.pk}"
    response["Content-Disposition"] = f'attachment; filename="{filename}.json"'
    return response

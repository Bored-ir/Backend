
from drf_spectacular.utils import (
    OpenApiResponse,
    extend_schema,
)
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    permission_classes,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from boards.models import Board, BoardMember, Workspace
from boards.serializers.board_serializer import (
    BoardCreateSerializer,
    BoardSerializer,
    BoardUpdateSerializer,
)
from boards.services.board_service import BoardService
from boards.services.recent_service import RecentService


def board_not_found_response():
    return Response(
        {"detail": "Board not found."},
        status=status.HTTP_404_NOT_FOUND,
    )


def workspace_not_found_response():
    return Response(
        {"detail": "Workspace not found."},
        status=status.HTTP_404_NOT_FOUND,
    )


@extend_schema(
    tags=["Boards"],
    summary="List my boards",
    description=(
        "Returns only boards owned by the authenticated user."
    ),
    responses={
        200: BoardSerializer(many=True),
        401: OpenApiResponse(
            description="Authentication required."
        ),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_boards(request):
    boards = BoardService.get_boards(request.user)

    serializer = BoardSerializer(
        boards,
        many=True,
    )

    return Response(
        serializer.data,
        status=status.HTTP_200_OK,
    )


@extend_schema(
    tags=["Boards"],
    summary="Create a board",
    description=(
        "Creates a board in a workspace owned by the authenticated "
        "user. The owner is assigned automatically, the current "
        "sprint number is initialized to 1, and the board starts "
        "unarchived. The workspace cannot be changed after creation."
    ),
    request=BoardCreateSerializer,
    responses={
        201: BoardSerializer,
        400: OpenApiResponse(
            description="Invalid request body."
        ),
        401: OpenApiResponse(
            description="Authentication required."
        ),
        404: OpenApiResponse(
            description="Workspace not found or not owned by the user."
        ),
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_board(request):
    serializer = BoardCreateSerializer(
        data=request.data,
    )

    serializer.is_valid(raise_exception=True)

    try:
        board = BoardService.create_board(
            user=request.user,
            validated_data=serializer.validated_data,
        )

    except Workspace.DoesNotExist:
        return workspace_not_found_response()

    except ValueError as exc:
        return Response(
            {"detail": str(exc)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    response_serializer = BoardSerializer(board)

    return Response(
        response_serializer.data,
        status=status.HTTP_201_CREATED,
    )


@extend_schema(
    tags=["Boards"],
    summary="Get a board I can access",
    description=(
        "Returns a board by ID if the authenticated user owns it or "
        "is a member. Successful reads update the user's recent boards."
    ),
    responses={
        200: BoardSerializer,
        401: OpenApiResponse(
            description="Authentication required."
        ),
        404: OpenApiResponse(
            description="Board not found."
        ),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def retrieve_board(request, board_id):
    try:
        board = BoardService.get_accessible_board(
            user=request.user,
            board_id=board_id,
        )

    except Board.DoesNotExist:
        return board_not_found_response()

    serializer = BoardSerializer(board)

    RecentService.touch(request.user.pk, "boards", board.pk)

    return Response(
        serializer.data,
        status=status.HTTP_200_OK,
    )


@extend_schema(
    tags=["Board Members"],
    summary="List members of a board",
    responses={200: OpenApiResponse(description="Board owner and members.")},
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_board_members(request, board_id):
    try:
        board = BoardService.get_accessible_board(user=request.user, board_id=board_id)
    except Board.DoesNotExist:
        return board_not_found_response()

    members = [{
        "member_id": board.owner_id,
        "username": board.owner.get_username(),
        "first_name": board.owner.first_name,
        "last_name": board.owner.last_name,
        "role": "owner",
        "role_display": "Owner",
        "joined_at": board.created_at,
    }]
    memberships = BoardMember.objects.filter(board=board).exclude(
        user_id=board.owner_id,
    ).select_related("user").order_by("joined_at", "user_id")
    members.extend({
        "member_id": membership.user_id,
        "username": membership.user.get_username(),
        "first_name": membership.user.first_name,
        "last_name": membership.user.last_name,
        "role": membership.role,
        "role_display": membership.get_role_display(),
        "joined_at": membership.joined_at,
    } for membership in memberships)
    return Response(members)


@extend_schema(
    tags=["Boards"],
    summary="Update my board",
    description=(
        "Partially updates a board owned by the authenticated user or "
        "managed by them as a board admin. "
        "Only the supplied editable fields change. The name, "
        "description, sprint duration, category, background color, "
        "and archive status may be changed. The workspace and "
        "current sprint number cannot be changed."
    ),
    request=BoardUpdateSerializer,
    responses={
        200: BoardSerializer,
        400: OpenApiResponse(
            description="Invalid request or unsupported fields."
        ),
        401: OpenApiResponse(
            description="Authentication required."
        ),
        403: OpenApiResponse(
            description="Only the board owner or a board admin can update it."
        ),
        404: OpenApiResponse(
            description="Board not found."
        ),
    },
)
@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def update_board(request, board_id):
    serializer = BoardUpdateSerializer(
        data=request.data,
    )

    serializer.is_valid(raise_exception=True)

    try:
        board = BoardService.update_board(
            user=request.user,
            board_id=board_id,
            validated_data=serializer.validated_data,
        )

    except Board.DoesNotExist:
        return board_not_found_response()

    except ValueError as exc:
        return Response(
            {"detail": str(exc)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    response_serializer = BoardSerializer(board)

    return Response(
        response_serializer.data,
        status=status.HTTP_200_OK,
    )


@extend_schema(
    tags=["Boards"],
    summary="Delete my board",
    description=(
        "Deletes a board owned by the authenticated user. "
        "Related records configured for cascading deletion "
        "may also be deleted."
    ),
    responses={
        204: OpenApiResponse(
            description="Board deleted successfully."
        ),
        401: OpenApiResponse(
            description="Authentication required."
        ),
        404: OpenApiResponse(
            description="Board not found."
        ),
    },
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_board(request, board_id):
    try:
        BoardService.delete_board(
            user=request.user,
            board_id=board_id,
        )

    except Board.DoesNotExist:
        return board_not_found_response()

    return Response(
        status=status.HTTP_204_NO_CONTENT,
    )

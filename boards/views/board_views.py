
import mimetypes

from django.http import FileResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiRequest,
    OpenApiResponse,
    extend_schema,
)
from rest_framework import serializers, status
from rest_framework.decorators import (
    api_view,
    parser_classes,
    permission_classes,
)
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.models import Profile
from boards.models import Board, BoardMember, Workspace
from boards.avatar_colors import AVATAR_PALETTE, avatar_text_color
from boards.serializers.board_serializer import (
    BoardCreateSerializer,
    BoardSerializer,
    BoardUpdateSerializer,
    BoardVisibilityUpdateSerializer,
    BoardBackgroundUploadSerializer,
)
from boards.services.board_service import BoardService
from boards.services.recent_service import RecentService
from boards.services.board_cache import BoardCache


class BoardMemberListItemSerializer(serializers.Serializer):
    member_id = serializers.IntegerField()
    display_name = serializers.CharField()
    avatar = serializers.URLField(allow_null=True)
    avatar_color = serializers.CharField()
    avatar_text_color = serializers.CharField()
    bio = serializers.CharField(allow_blank=True)
    skills = serializers.CharField(allow_blank=True)
    role = serializers.CharField()
    role_display = serializers.CharField()
    joined_at = serializers.DateTimeField()


class AvatarColorSerializer(serializers.Serializer):
    avatar_color = serializers.CharField()
    avatar_text_color = serializers.CharField()


def _board_member_data(
    request, user, *, member_id, role, role_display, joined_at, avatar_color
):
    """Return the identity and board role fields used by the member list."""
    from django.urls import reverse

    try:
        profile = user.profile
    except Profile.DoesNotExist:
        profile = None

    avatar = None
    if profile and profile.avatar:
        avatar = request.build_absolute_uri(
            reverse("accounts:member-avatar", args=[user.pk])
        )
    return {
        "member_id": member_id,
        "display_name": user.display_name,
        "avatar": avatar,
        "avatar_color": avatar_color,
        "avatar_text_color": avatar_text_color(avatar_color),
        "bio": profile.bio if profile else "",
        "skills": profile.skills if profile else "",
        "role": role,
        "role_display": role_display,
        "joined_at": joined_at,
    }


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
    return Response(
        BoardCache.remember_owned_boards(
            user_id=request.user.pk,
            loader=lambda: list(
                BoardSerializer(BoardService.get_boards(request.user), many=True).data
            ),
        ),
        status=status.HTTP_200_OK,
    )


@extend_schema(
    tags=["Boards"],
    summary="Create a board",
    description=(
        "Creates a board in a workspace owned by the authenticated "
        "user. The owner is assigned automatically, the current "
        "sprint number is initialized to 1, and the board starts "
        "unarchived and private by default. Set is_public to true to allow "
        "authenticated non-members to view it. Optionally provide "
        "cover_image_id (1 through 20) to select a predefined cover. "
        "The workspace cannot be changed after creation."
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
        "is a member, or if the board is public. Public boards are readable "
        "by any authenticated user. Successful reads update the user's recent boards."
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

    RecentService.touch(request.user.pk, "boards", board.pk)

    return Response(
        BoardCache.remember_board_response(
            board_id=board.pk,
            user_id=request.user.pk,
            endpoint="board-detail",
            loader=lambda: BoardSerializer(board).data,
        ),
        status=status.HTTP_200_OK,
    )


@extend_schema(
    tags=["Board Members"],
    summary="List members of a board",
    description="Returns the board owner and members with their profile basics and role. This response can populate the card assignee picker; card updates accept the selected user IDs as assignee_ids.",
    responses={
        200: BoardMemberListItemSerializer(many=True),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="The user cannot access this board."),
        404: OpenApiResponse(description="Board not found."),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_board_members(request, board_id):
    try:
        board = BoardService.get_accessible_board(user=request.user, board_id=board_id)
    except Board.DoesNotExist:
        return board_not_found_response()
      
    def load_members():
        members = [_board_member_data(
            request,
            board.owner,
            member_id=board.owner_id,
            role="owner",
            role_display="Owner",
            joined_at=board.created_at,
            avatar_color=board.owner_avatar_color,
        )]
        memberships = BoardMember.objects.filter(board=board).exclude(
            user_id=board.owner_id,
        ).select_related("user", "user__profile").order_by("joined_at", "user_id")
        members.extend(_board_member_data(
            request,
            membership.user,
            member_id=membership.user_id,
            role=membership.role,
            role_display=membership.get_role_display(),
            joined_at=membership.joined_at,
            avatar_color=membership.avatar_color,
        ) for membership in memberships)
        return members

    return Response(BoardCache.remember_board_response(
        board_id=board.pk,
        user_id=request.user.pk,
        endpoint="board-members",
        parameters={"host": request.get_host(), "secure": request.is_secure()},
        loader=load_members,
    ))


@extend_schema(
    tags=["Board Members"],
    summary="Get the avatar color palette",
    description="Returns the 20 supported avatar background colors and their readable text colors.",
    responses={200: AvatarColorSerializer(many=True)},
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def avatar_color_palette(request):
    return Response(AVATAR_PALETTE)


@extend_schema(
    tags=["Boards"],
    summary="Update my board",
    description=(
        "Partially updates a board owned by the authenticated user or "
        "managed by them as a board admin. Only the owner may change the "
        "board name or description. "
        "Only the supplied editable fields change. The name, "
        "description, sprint duration, fixed sprint-one start date, category, background color, "
        "icon ID and cover_image_id from 1 through 20 and archive status may be changed by an owner or admin; "
        "only the owner may change public/private visibility. "
        "Public boards can be viewed by authenticated non-members; only board owners/admins or members with existing write permission can change content. "
        "Setting the sprint-one start date recalculates current_sprint_number "
        "from the start date and sprint duration. The workspace and current "
        "sprint number cannot be set directly."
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
    tags=["Board Visibility"],
    summary="Change board visibility",
    description=(
        "Changes only the board's public/private visibility. Public boards "
        "can be viewed by authenticated users without board membership. "
        "Only the board owner can change this setting."
    ),
    request=BoardVisibilityUpdateSerializer,
    responses={
        200: BoardSerializer,
        400: OpenApiResponse(description="Invalid request body."),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="Only the board owner can change visibility."),
        404: OpenApiResponse(description="Board not found."),
    },
)
@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def update_board_visibility(request, board_id):
    serializer = BoardVisibilityUpdateSerializer(data=request.data)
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

    return Response(BoardSerializer(board).data, status=status.HTTP_200_OK)


@extend_schema(
    methods=["PUT"],
    tags=["Boards"],
    summary="Upload a board background image",
    description=(
        "Uploads a JPEG, PNG, GIF, or WEBP image up to 10 MB. The board owner "
        "or an admin may replace the uploaded image. This does not change the "
        "predefined cover_image_id."
    ),
    request=OpenApiRequest(
        request=BoardBackgroundUploadSerializer,
        encoding={"image": {"contentType": "image/*"}},
    ),
    responses={
        200: BoardSerializer,
        400: OpenApiResponse(description="Invalid image or image exceeds 10 MB."),
        403: OpenApiResponse(description="Only the board owner or an admin can update its background."),
        404: OpenApiResponse(description="Board not found."),
    },
)
@extend_schema(
    methods=["GET"],
    tags=["Boards"],
    summary="Get a board background image",
    description="Streams the uploaded image to a user who can access the board.",
    responses={
        200: OpenApiResponse(response=OpenApiTypes.BINARY, description="Board background image."),
        403: OpenApiResponse(description="User cannot access this board."),
        404: OpenApiResponse(description="Board or background image not found."),
    },
)
@extend_schema(
    methods=["DELETE"],
    tags=["Boards"],
    summary="Delete a board background image",
    description="Deletes the uploaded background image. The predefined cover_image_id is unchanged.",
    request=None,
    responses={
        204: OpenApiResponse(description="Background image deleted."),
        403: OpenApiResponse(description="Only the board owner or an admin can update its background."),
        404: OpenApiResponse(description="Board or background image not found."),
    },
)
@api_view(["GET", "PUT", "DELETE"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def board_background(request, board_id):
    if request.method == "GET":
        try:
            board = BoardService.get_accessible_board(request.user, board_id)
        except Board.DoesNotExist:
            return board_not_found_response()
        if not board.background_image:
            return Response({"detail": "Board background image not found."}, status=404)
        try:
            image_file = board.background_image.open("rb")
        except (FileNotFoundError, OSError):
            return Response({"detail": "Board background image not found."}, status=404)
        content_type = mimetypes.guess_type(board.background_image.name)[0] or "application/octet-stream"
        response = FileResponse(image_file, content_type=content_type, as_attachment=False)
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response

    try:
        board = BoardService.get_editable_board(request.user, board_id)
    except Board.DoesNotExist:
        return board_not_found_response()

    if request.method == "PUT":
        serializer = BoardBackgroundUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        old_image = board.background_image
        old_name = old_image.name if old_image else None
        try:
            board.background_image.save(
                serializer.validated_data["image"].name,
                serializer.validated_data["image"],
                save=False,
            )
            board.save(update_fields=["background_image", "updated_at"])
        except Exception:
            if board.background_image and board.background_image.name != old_name:
                board.background_image.delete(save=False)
            raise
        if old_name:
            old_image.storage.delete(old_name)
        return Response(BoardSerializer(board).data, status=200)

    if not board.background_image:
        return Response({"detail": "Board background image not found."}, status=404)
    old_image = board.background_image
    board.background_image = None
    board.save(update_fields=["background_image", "updated_at"])
    old_image.storage.delete(old_image.name)
    return Response(status=204)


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

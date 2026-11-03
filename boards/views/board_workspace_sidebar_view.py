
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from boards.models import Workspace
from boards.serializers.board_workspace_sidebar_serializer import (
    BoardWorkspaceSidebarSerializer,
)
from boards.services.board_workspace_sidebar_service import (
    BoardWorkspaceSidebarService,
)


@extend_schema(
    tags=["Boards"],
    summary="Get workspace boards for sidebar",
    description=(
        "Returns all boards belonging to the specified workspace, "
        "including archived boards and all fields defined on the "
        "Board model. Only the authenticated owner of the workspace "
        "is allowed to access this data."
    ),
    responses={
        200: BoardWorkspaceSidebarSerializer(many=True),
        401: OpenApiResponse(
            description="Authentication required."
        ),
        404: OpenApiResponse(
            description=(
                "Workspace not found or not owned by the "
                "authenticated user."
            )
        ),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def board_workspace_sidebar_api(request, workspace_id):
    try:
        boards = BoardWorkspaceSidebarService.get_workspace_boards(
            user=request.user,
            workspace_id=workspace_id,
        )

    except Workspace.DoesNotExist:
        return Response(
            {"detail": "Workspace not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    serializer = BoardWorkspaceSidebarSerializer(
        boards,
        many=True,
    )

    return Response(
        serializer.data,
        status=status.HTTP_200_OK,
    )

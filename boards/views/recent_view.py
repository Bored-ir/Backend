from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from boards.serializers.board_serializer import RecentBoardSerializer
from boards.serializers.workspace_serializer import RecentWorkspaceSerializer
from boards.services.recent_service import RecentService


class RecentItemsResponseSerializer(serializers.Serializer):
    recent_boards = RecentBoardSerializer(many=True)
    recent_workspaces = RecentWorkspaceSerializer(many=True)


@extend_schema(
    tags=["Recent"],
    summary="Get recent boards and workspaces",
    description="Returns the authenticated user's recently visited boards and workspaces.",
    responses={200: RecentItemsResponseSerializer},
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def recent_api(request):
    boards = RecentService.get(request.user, "boards")
    workspaces = RecentService.get(request.user, "workspaces")
    return Response({
        "recent_boards": RecentBoardSerializer(boards, many=True).data,
        "recent_workspaces": RecentWorkspaceSerializer(workspaces, many=True).data,
    })

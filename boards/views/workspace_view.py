
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from drf_spectacular.utils import extend_schema

from boards.serializers.workspace_serializer import (
    WorkspaceListQuerySerializer,
    WorkspaceListSerializer,
)
from boards.services.workspace_service import WorkspaceService


@extend_schema(
    tags=["Workspaces"],
    summary="List authenticated user's workspaces",
    description=(
        "Returns workspaces owned by the authenticated user. "
        "Optionally filter by workspace name or description using "
        "'search'. Sort by 'recent' or 'most_board'. "
        "The default sort is 'recent'."
    ),
    parameters=[WorkspaceListQuerySerializer],
    responses={
        200: WorkspaceListSerializer(many=True),
        400: None,
        401: None,
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def workspace_list_api(request):
    query_serializer = WorkspaceListQuerySerializer(
        data=request.query_params
    )
    query_serializer.is_valid(raise_exception=True)

    search = query_serializer.validated_data.get("search", "")
    sort = query_serializer.validated_data.get("sort", "recent")

    workspaces = WorkspaceService.get_workspaces(
        user=request.user,
        search=search,
        sort=sort,
    )

    response_serializer = WorkspaceListSerializer(
        workspaces,
        many=True,
    )

    return Response(
        response_serializer.data,
        status=status.HTTP_200_OK,
    )

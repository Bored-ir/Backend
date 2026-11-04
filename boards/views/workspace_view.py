
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django.db.models import Q
from boards.models import Workspace
from boards.serializers.workspace_serializer import (
    WorkspaceCreateSerializer,
    WorkspaceDetailSerializer,
    WorkspaceUpdateSerializer,
)
from django.utils import timezone
from boards.services.recent_service import RecentService

from drf_spectacular.utils import extend_schema

from boards.serializers.workspace_serializer import (
    WorkspaceListQuerySerializer,
    WorkspaceListSerializer,
)
from boards.services.workspace_service import WorkspaceService


@extend_schema(
    methods=["GET"],
    tags=["Workspaces"],
    summary="List authenticated user's workspaces",
    description=(
        "Returns workspaces owned by the user or containing boards "
        "the user owns or belongs to. "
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
@extend_schema(
    methods=["POST"],
    request=WorkspaceCreateSerializer,
    responses={201: WorkspaceDetailSerializer},
    tags=["Workspaces"],
    summary="Create a workspace",
)
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def workspace_list_api(request):
    if request.method == "POST":
        serializer = WorkspaceCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        workspace = Workspace.objects.create(owner=request.user, **serializer.validated_data)
        return Response(WorkspaceDetailSerializer(workspace).data, status=status.HTTP_201_CREATED)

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


@extend_schema(
    methods=["GET"], tags=["Workspaces"], summary="Get a workspace",
    responses={200: WorkspaceDetailSerializer, 404: None},
)
@extend_schema(
    methods=["PATCH"], tags=["Workspaces"], summary="Partially update a workspace",
    request=WorkspaceUpdateSerializer,
    responses={200: WorkspaceDetailSerializer, 400: None, 404: None},
)
@extend_schema(
    methods=["DELETE"], tags=["Workspaces"], summary="Delete an empty workspace",
    responses={204: None, 404: None, 409: None},
)
@api_view(["GET", "PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def workspace_update_api(request, workspace_id):
    if request.method == "GET":
        can_access = Workspace.objects.filter(pk=workspace_id).filter(
            Q(owner=request.user)
            | Q(boards__owner=request.user)
            | Q(boards__memberships__user=request.user)
        ).distinct().exists()
        if not can_access:
            return Response({"detail": "Workspace not found."}, status=404)
        workspace = Workspace.objects.get(pk=workspace_id)
        visited_at = RecentService.touch(request.user.pk, "workspaces", workspace_id)
        data = WorkspaceDetailSerializer(workspace).data
        data["visited_at"] = visited_at
        return Response(data)

    if request.method == "DELETE":
        try:
            workspace = Workspace.objects.get(pk=workspace_id, owner=request.user)
        except Workspace.DoesNotExist:
            return Response({"detail": "Workspace not found."}, status=404)
        if workspace.boards.exists():
            return Response(
                {"detail": "Delete or move all boards in this workspace before deleting it."},
                status=409,
            )
        workspace.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    serializer = WorkspaceUpdateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    updated = Workspace.objects.filter(pk=workspace_id, owner=request.user).update(
        **serializer.validated_data, updated_at=timezone.now()
    )
    if not updated:
        return Response({"detail": "Workspace not found."}, status=404)
    workspace = Workspace.objects.get(pk=workspace_id, owner=request.user)
    return Response(WorkspaceDetailSerializer(workspace).data)

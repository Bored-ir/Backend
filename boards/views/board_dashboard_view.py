
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from boards.serializers.board_dashboard_serializer import (
    BoardDashboardQuerySerializer,
    BoardDashboardResponseSerializer,
)
from boards.services.board_dashboard_service import BoardDashboardService


@extend_schema(
    tags=["Boards"],
    summary="Get my board dashboard",
    description=(
        "Returns boards owned by the authenticated user and boards "
        "where the user is a member, grouped by workspace. "
        "Each board is labeled 'manageable' if the user owns it or "
        "has the admin membership role; otherwise it is labeled "
        "'view_only'. Search matches workspace name, board name, "
        "and board description. The access filter supports 'all' "
        "and 'manageable'."
    ),
    parameters=[BoardDashboardQuerySerializer],
    responses={
        200: BoardDashboardResponseSerializer,
        400: OpenApiResponse(
            description="Invalid search or access parameter."
        ),
        401: OpenApiResponse(
            description="Authentication required."
        ),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def board_dashboard_api(request):
    query_serializer = BoardDashboardQuerySerializer(
        data=request.query_params,
    )
    query_serializer.is_valid(raise_exception=True)

    search = query_serializer.validated_data["search"]
    access = query_serializer.validated_data["access"]

    dashboard_data = BoardDashboardService.get_dashboard(
        user=request.user,
        search=search,
        access=access,
    )

    response_serializer = BoardDashboardResponseSerializer(
        dashboard_data,
        context={"request": request},
    )

    return Response(
        response_serializer.data,
        status=status.HTTP_200_OK,
    )

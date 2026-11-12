
from drf_spectacular.utils import OpenApiResponse, extend_schema

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from boards.serializers.board_list_serializer import (
    BoardFilterOptionsResponseSerializer,
    BoardKanbanResponseSerializer,
    BoardListCreateSerializer,
    BoardListQuerySerializer,
    BoardListUpdateSerializer,
    BoardListWithCardsSerializer,
    BoardStatusQuerySerializer,
    BoardStatusResponseSerializer,
)

from boards.services.board_list_service import BoardListService


# =========================================================
# FILTER OPTIONS
# =========================================================

@extend_schema(
    tags=["Board Lists"],
    summary="Get board filter options",
    description=(
        "Returns the filter values available for cards in this board: "
        "priorities, labels, and story points. Also returns "
        "the board's own category. The authenticated user must own "
        "the board or be a member of it."
    ),
    responses={
        200: BoardFilterOptionsResponseSerializer,
        401: OpenApiResponse(
            description="Authentication required."
        ),
        404: OpenApiResponse(
            description="Board not found or access denied."
        ),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def board_filter_options_api(request, board_id):

    data = BoardListService.get_filter_options(
        user=request.user,
        board_id=board_id,
    )

    serializer = BoardFilterOptionsResponseSerializer(data)

    return Response(
        serializer.data,
        status=status.HTTP_200_OK,
    )


# =========================================================
# BOARD STATUS
# =========================================================

@extend_schema(
    tags=["Board Lists"],
    summary="Get board status",
    description=(
        "Returns whole-board progress, selected sprint progress, "
        "sprint capacity usage, sprint timing, and the cards assigned "
        "to the selected sprint. "
        "\n\n"
        "The optional sprint_number query parameter selects a specific "
        "sprint. If it is omitted, the current sprint is calculated "
        "using the number of days elapsed since the board's original "
        "sprint start date divided by its sprint duration, plus one. "
        "\n\n"
        "For example, if 6 days have passed and the sprint duration is "
        "14 days, the current sprint is sprint 1. If 16 days have passed, "
        "the current sprint is sprint 2. "
        "\n\n"
        "The board's sprint start date must represent the original "
        "start date of sprint 1."
    ),
    parameters=[
        BoardStatusQuerySerializer,
    ],
    responses={
        200: BoardStatusResponseSerializer,
        400: OpenApiResponse(
            description="Invalid sprint number or sprint configuration."
        ),
        401: OpenApiResponse(
            description="Authentication required."
        ),
        403: OpenApiResponse(
            description="You do not have access to this board."
        ),
        404: OpenApiResponse(
            description="Board not found."
        ),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def board_status_api(request, board_id):

    # -----------------------------------------------------
    # VALIDATE QUERY PARAMETERS
    # -----------------------------------------------------

    query_serializer = BoardStatusQuerySerializer(
        data=request.query_params,
    )

    query_serializer.is_valid(
        raise_exception=True,
    )

    sprint_number = query_serializer.validated_data.get(
        "sprint_number"
    )

    # -----------------------------------------------------
    # GET BOARD STATUS
    # -----------------------------------------------------

    data = BoardListService.get_board_status(
        user=request.user,
        board_id=board_id,
        sprint_number=sprint_number,
    )

    # -----------------------------------------------------
    # SERIALIZE RESPONSE
    # -----------------------------------------------------

    response_serializer = BoardStatusResponseSerializer(
        data,
    )

    return Response(
        response_serializer.data,
        status=status.HTTP_200_OK,
    )


# =========================================================
# BOARD LISTS: GET / POST
# =========================================================

@extend_schema(
    methods=["GET"],
    tags=["Board Lists"],
    summary="Get board lists and cards",
    description=(
        "Returns the board's active lists and their non-archived cards. "
        "Supports searching card titles and descriptions and filtering "
        "by priority, label, and story point."
    ),
    parameters=[
        BoardListQuerySerializer,
    ],
    responses={
        200: BoardKanbanResponseSerializer,
        400: OpenApiResponse(
            description="Invalid search or filter parameters."
        ),
        401: OpenApiResponse(
            description="Authentication required."
        ),
        404: OpenApiResponse(
            description="Board not found or access denied."
        ),
    },
)
@extend_schema(
    methods=["POST"],
    tags=["Board Lists"],
    summary="Create a board list",
    description=(
        "Creates a new empty list in the selected board. "
        "This endpoint does not create cards. "
        "Only the board owner or an ADMIN member can create lists."
    ),
    request=BoardListCreateSerializer,
    responses={
        201: BoardListWithCardsSerializer,
        400: OpenApiResponse(
            description="Invalid board list data."
        ),
        401: OpenApiResponse(
            description="Authentication required."
        ),
        403: OpenApiResponse(
            description="You cannot manage this board."
        ),
        404: OpenApiResponse(
            description="Board not found or access denied."
        ),
    },
)
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def board_lists_api(request, board_id):

    # -----------------------------------------------------
    # GET
    # -----------------------------------------------------

    if request.method == "GET":

        query_serializer = BoardListQuerySerializer(
            data=request.query_params,
        )

        query_serializer.is_valid(
            raise_exception=True,
        )

        data = BoardListService.get_board_lists(
            user=request.user,
            board_id=board_id,
            filters=query_serializer.validated_data,
        )

        response_serializer = BoardKanbanResponseSerializer(
            data,
        )

        return Response(
            response_serializer.data,
            status=status.HTTP_200_OK,
        )

    # -----------------------------------------------------
    # POST
    #
    # Create an empty board list.
    # -----------------------------------------------------

    serializer = BoardListCreateSerializer(
        data=request.data,
    )

    serializer.is_valid(
        raise_exception=True,
    )

    board_list = BoardListService.create_board_list(
        user=request.user,
        board_id=board_id,
        validated_data=serializer.validated_data,
    )

    response_serializer = BoardListWithCardsSerializer(
        board_list,
    )

    return Response(
        response_serializer.data,
        status=status.HTTP_201_CREATED,
    )


# =========================================================
# BOARD LIST DETAIL: PUT / PATCH / DELETE
# =========================================================

@extend_schema(
    methods=["PUT", "PATCH"],
    tags=["Board Lists"],
    summary="Update a board list",
    description=(
        "Updates an existing board list. Only the name and position "
        "can be changed. Cards cannot be created, updated, or deleted "
        "through this endpoint."
    ),
    request=BoardListUpdateSerializer,
    responses={
        200: BoardListWithCardsSerializer,
        400: OpenApiResponse(
            description="Invalid update data or unsupported fields."
        ),
        401: OpenApiResponse(
            description="Authentication required."
        ),
        403: OpenApiResponse(
            description="You cannot manage this board."
        ),
        404: OpenApiResponse(
            description="Board or list not found."
        ),
    },
)
@extend_schema(
    methods=["DELETE"],
    tags=["Board Lists"],
    summary="Delete a board list",
    description=(
        "Deletes the selected board list and all cards inside it. "
        "Dependent card records are deleted according to their "
        "existing ForeignKey relationships. Only the board owner "
        "or an ADMIN member can delete a list."
    ),
    responses={
        204: OpenApiResponse(
            description="List and its cards deleted successfully."
        ),
        401: OpenApiResponse(
            description="Authentication required."
        ),
        403: OpenApiResponse(
            description="You cannot manage this board."
        ),
        404: OpenApiResponse(
            description="Board or list not found."
        ),
    },
)
@api_view(["PUT", "PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def board_list_detail_api(request, board_id, list_id):

    # -----------------------------------------------------
    # DELETE
    # -----------------------------------------------------

    if request.method == "DELETE":

        BoardListService.delete_board_list(
            user=request.user,
            board_id=board_id,
            list_id=list_id,
        )

        return Response(
            status=status.HTTP_204_NO_CONTENT,
        )

    # -----------------------------------------------------
    # PUT / PATCH
    # -----------------------------------------------------

    serializer = BoardListUpdateSerializer(
        data=request.data,
        partial=request.method == "PATCH",
    )

    serializer.is_valid(
        raise_exception=True,
    )

    board_list = BoardListService.update_board_list(
        user=request.user,
        board_id=board_id,
        list_id=list_id,
        validated_data=serializer.validated_data,
    )

    response_serializer = BoardListWithCardsSerializer(
        board_list,
    )

    return Response(
        response_serializer.data,
        status=status.HTTP_200_OK,
    )

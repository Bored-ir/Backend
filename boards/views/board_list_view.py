
from collections import defaultdict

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
from boards.services.semantic_search_service import SemanticSearchService
from boards.services.board_cache import BoardCache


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
    BoardListService._get_accessible_board(request.user, board_id)
    return Response(
        BoardCache.remember_board_response(
            board_id=board_id,
            user_id=request.user.pk,
            endpoint="filter-options",
            loader=lambda: BoardFilterOptionsResponseSerializer(
                BoardListService.get_filter_options(
                    user=request.user,
                    board_id=board_id,
                )
            ).data,
        ),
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

    query_serializer = BoardStatusQuerySerializer(
        data=request.query_params,
    )

    query_serializer.is_valid(
        raise_exception=True,
    )

    sprint_number = query_serializer.validated_data.get(
        "sprint_number"
    )
    BoardListService._get_accessible_board(request.user, board_id)

    return Response(
        BoardCache.remember_board_response(
            board_id=board_id,
            user_id=request.user.pk,
            endpoint="board-status",
            parameters={"sprint_number": sprint_number},
            loader=lambda: BoardStatusResponseSerializer(
                BoardListService.get_board_status(
                    user=request.user,
                    board_id=board_id,
                    sprint_number=sprint_number,
                )
            ).data,
        ),
        status=status.HTTP_200_OK,
    )


# =========================================================
# SEMANTIC SEARCH HELPER
# =========================================================

def _get_semantic_board_lists(
    user,
    board_id,
    filters,
):
    """
    Returns the board's active lists with their semantically
    matching cards.

    Access validation and board retrieval are delegated to
    BoardListService.

    SemanticSearchService returns actual Card objects ordered
    by similarity. We group those cards by board_list_id and
    attach them to the corresponding lists through api_cards.
    """

    # First retrieve the board and its active lists.
    # This preserves the existing board access validation.
    board_data = BoardListService.get_board_lists(
        user=user,
        board_id=board_id,
        filters={},
    )

    search_query = filters.get("search")

    card_filters = {
        "priority": filters.get("priority"),
        "label": filters.get("label"),
        "story_point": filters.get("story_point"),
    }

    # Remove empty filters.
    card_filters = {
        key: value
        for key, value in card_filters.items()
        if value is not None and value != ""
    }

    # Retrieve the closest 50% of matching cards.
    matching_cards = SemanticSearchService.search_cards(
        board_id=board_id,
        query=search_query,
        filters=card_filters,
    )

    # Group cards by their board list.
    cards_by_list = defaultdict(list)

    for card in matching_cards:
        cards_by_list[card.board_list_id].append(card)

    # Attach the semantic results to the existing lists.
    for board_list in board_data["lists"]:
        board_list.api_cards = cards_by_list.get(
            board_list.id,
            [],
        )
    
    return board_data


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
        "by priority, label, and story point. "
        "\n\n"
        "Set use_embedding=true to enable semantic search. Semantic "
        "search uses the search query to find similar cards and returns "
        "the closest 50% of matching cards. A non-empty search query "
        "is required when semantic search is enabled. "
        "\n\n"
        "When use_embedding is omitted or false, the existing normal "
        "search behavior is used."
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
        503: OpenApiResponse(
            description="Semantic search is temporarily unavailable."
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

        filters = query_serializer.validated_data

        use_embedding = filters.get(
            "use_embedding",
            False,
        )

        search = filters.get("search", "")

        if use_embedding:

            # Semantic search requires a non-empty query.
            search_query = filters.get("search")

            if not search_query or not search_query.strip():
                return Response(
                    {
                        "search": [
                            "A non-empty search query is required "
                            "when use_embedding=true."
                        ]
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            data = _get_semantic_board_lists(
                user=request.user,
                board_id=board_id,
                filters=filters,
            )

        elif not search:

            # Validate board access before any cached response is returned.
            BoardListService._get_accessible_board(request.user, board_id)

            def load_board_lists():
                data = BoardListService.get_board_lists(
                    user=request.user,
                    board_id=board_id,
                    filters=filters,
                )
                return BoardKanbanResponseSerializer(data).data

            return Response(
                BoardCache.remember_board_response(
                    board_id=board_id,
                    user_id=request.user.pk,
                    endpoint="board-lists",
                    parameters={
                        key: value
                        for key, value in filters.items()
                        if value not in (None, "")
                    },
                    loader=load_board_lists,
                ),
                status=status.HTTP_200_OK,
            )

        else:

            # Preserve the existing normal search behavior.
            data = BoardListService.get_board_lists(
                user=request.user,
                board_id=board_id,
                filters=filters,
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

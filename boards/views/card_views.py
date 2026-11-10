from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from drf_spectacular.utils import OpenApiExample, OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from boards.models import Board, BoardList, Card, CardLabel, CardChecklist, ChecklistItem
from boards.serializers.card_serializers import (
    CardSerializer, CardLabelSerializer, CardChecklistSerializer, ChecklistItemSerializer,
    CommentSerializer, CommentUpdateSerializer,
)
from boards.services.board_service import BoardService


from boards.services.activity_service import ActivityService

def _board_access(request, board_id, editable=False):
    try:
        board = (BoardService.get_editable_board if editable else BoardService.get_accessible_board)(request.user, board_id)
    except Board.DoesNotExist:
        if Board.objects.filter(pk=board_id).exists():
            return None, Response({"detail": "You do not have access to this board."}, status=403)
        return None, Response({"detail": "Board not found."}, status=404)
    except PermissionDenied as exc:
        return None, Response({"detail": str(exc.detail)}, status=403)
    return board, None


def _card_access(request, card_id, editable=False):
    try:
        card = Card.objects.select_related("board", "board_list", "assignee").get(pk=card_id)
    except Card.DoesNotExist:
        return None, None, Response({"detail": "Card not found."}, status=404)
    board, error = _board_access(request, card.board_id, editable=editable)
    if error:
        return None, None, error
    return card, board, None


@extend_schema(methods=["GET"], tags=["Cards"], summary="List cards in a board", description="GET /api/boards/{board_id}/cards/ — returns cards the user can access. No request body.", parameters=[OpenApiParameter("list_id", int, required=False, location=OpenApiParameter.QUERY, description="Optional board-list ID to filter cards.")], responses={200: CardSerializer(many=True), 400: OpenApiResponse(description="list_id must be a valid list ID in this board."), 403: OpenApiResponse(description="User is not a board member."), 404: OpenApiResponse(description="Board not found.")}, examples=[OpenApiExample("Card list response", value=[{"id": 18, "board_id": 3, "card_number": 4, "board_list_id": 7, "title": "Implement retries", "description": "", "priority": "medium", "assignee": None, "labels": [], "sprint_number": 1, "story_point": None, "position": 0, "due_date": None, "completed_at": None, "is_archived": False, "checklist": None}], response_only=True, status_codes=["200"]), OpenApiExample("Invalid list filter", value={"list_id": ["Choose a list from this board."]}, response_only=True, status_codes=["400"])])
@extend_schema(methods=["POST"], tags=["Cards"], summary="Create a card in a board", description="POST /api/boards/{board_id}/cards/ — creates a card in a list belonging to this board. Required request fields: board_list_id, title. Optional: description, priority, assignee_id, label_ids, sprint_number, story_point, due_date. Card number, position, creator and default sprint are assigned by the server.", request=CardSerializer, responses={201: CardSerializer, 400: OpenApiResponse(description="Invalid fields or list/label from another board."), 403: OpenApiResponse(description="User is not a board member."), 404: OpenApiResponse(description="Board not found.")}, examples=[OpenApiExample("Create card request", value={"board_list_id": 7, "title": "Implement retries", "description": "", "priority": "medium", "label_ids": [], "story_point": 3}, request_only=True), OpenApiExample("Card created", value={"id": 18, "board_id": 3, "card_number": 4, "board_list_id": 7, "title": "Implement retries", "description": "", "priority": "medium", "assignee": None, "labels": [], "sprint_number": 1, "story_point": 3, "position": 0, "due_date": None, "completed_at": None, "is_archived": False, "checklist": None}, response_only=True, status_codes=["201"]), OpenApiExample("Invalid request", value={"title": ["This field is required."]}, response_only=True, status_codes=["400"])])
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def board_cards(request, board_id):
    board, error = _board_access(request, board_id)
    if error:
        return error
    if request.method == "GET":
        cards = Card.objects.filter(board=board).select_related("board_list", "assignee").prefetch_related("labels", "checklist__items")
        list_id = request.query_params.get("list_id")
        if list_id:
            try:
                list_id = int(list_id)
            except (TypeError, ValueError):
                return Response({"list_id": ["Enter a valid integer."]}, status=400)
            if not BoardList.objects.filter(pk=list_id, board=board).exists():
                return Response({"list_id": ["Choose a list from this board."]}, status=400)
            cards = cards.filter(board_list_id=list_id)
        return Response(CardSerializer(cards, many=True, context={"board": board}).data)

    serializer = CardSerializer(data=request.data, context={"board": board})
    serializer.is_valid(raise_exception=True)
    with transaction.atomic():
        locked_board = Board.objects.select_for_update().get(pk=board.pk)
        board_list = serializer.validated_data["board_list"]
        position = Card.objects.filter(board_list=board_list).aggregate(value=Max("position"))["value"]
        card = serializer.save(
            board=locked_board,
            card_number=locked_board.next_card_number,
            created_by_user=request.user,
            position=(position + 1) if position is not None else 0,
            sprint_number=serializer.validated_data.get("sprint_number") or locked_board.current_sprint_number,
            completed_at=timezone.now() if board_list.list_type == BoardList.ListType.DONE else None,
        )
        ActivityService.log_card_event(
            card=card,
            actor=request.user,
            action="card.created",
            description=f"Created card '{card.title}'.",
            new_value=card.title,
        )
        locked_board.next_card_number += 1
        locked_board.save(update_fields=["next_card_number"])
    return Response(CardSerializer(card, context={"board": board}).data, status=201)


@extend_schema(
    methods=["GET"],
    tags=["Cards"],
    summary="Get a card by ID",
    description="GET /api/boards/cards/{card_id}/ — no request body; invalid or inaccessible IDs return 404/403.",
    responses={
        200: CardSerializer,
        403: OpenApiResponse(description="User is not a board member."),
        404: OpenApiResponse(description="Card not found."),
    },
    examples=[
        OpenApiExample(
            "Card response",
            value={
                "id": 18,
                "board_id": 3,
                "card_number": 4,
                "board_list_id": 7,
                "title": "Implement retries",
                "description": "",
                "priority": "medium",
                "assignee": None,
                "labels": [],
                "sprint_number": 1,
                "story_point": None,
                "position": 0,
                "due_date": None,
                "completed_at": None,
                "is_archived": False,
                "checklist": None,
            },
            response_only=True,
            status_codes=["200"],
        )
    ],
)
@extend_schema(
    methods=["PATCH", "PUT"],
    tags=["Cards"],
    summary="Update a card by ID",
    description="PATCH or PUT /api/boards/cards/{card_id}/. Request body uses writable card fields; PUT requires required fields, while PATCH updates supplied fields only. Success is 200; invalid fields return 400.",
    request=CardSerializer,
    responses={
        200: CardSerializer,
        400: OpenApiResponse(description="Invalid card data."),
        403: OpenApiResponse(description="User is not a board member."),
        404: OpenApiResponse(description="Card not found."),
    },
    examples=[
        OpenApiExample(
            "Patch card request",
            value={"title": "Updated task title", "priority": "high", "story_point": 5},
            request_only=True,
        ),
        OpenApiExample(
            "Put card request",
            value={
                "board_list_id": 7,
                "title": "Updated task title",
                "description": "",
                "priority": "high",
                "assignee_id": None,
                "label_ids": [],
                "sprint_number": 1,
                "story_point": 5,
                "due_date": None,
                "is_archived": False,
            },
            request_only=True,
        ),
        OpenApiExample(
            "Updated card",
            value={
                "id": 18,
                "board_id": 3,
                "card_number": 4,
                "board_list_id": 7,
                "title": "Updated task title",
                "description": "",
                "priority": "high",
                "assignee": None,
                "labels": [],
                "sprint_number": 1,
                "story_point": 5,
                "position": 0,
                "due_date": None,
                "completed_at": None,
                "is_archived": False,
                "checklist": None,
            },
            response_only=True,
            status_codes=["200"],
        ),
        OpenApiExample(
            "Invalid card data",
            value={"priority": ["Select a valid choice."]},
            response_only=True,
            status_codes=["400"],
        ),
    ],
)
@extend_schema(
    methods=["DELETE"],
    tags=["Cards"],
    summary="Delete a card",
    description="DELETE /api/boards/cards/{card_id}/ — no request body; returns an empty 204 response. Invalid or inaccessible IDs return 404/403.",
    responses={
        204: OpenApiResponse(description="Card deleted; empty response body."),
        403: OpenApiResponse(description="User is not a board member."),
        404: OpenApiResponse(description="Card not found."),
    },
)
@api_view(["GET", "PATCH", "PUT", "DELETE"])
@permission_classes([IsAuthenticated])
def card_detail(request, card_id):
    card, board, error = _card_access(request, card_id)

    if error:
        return error

    if request.method == "GET":
        return Response(CardSerializer(card, context={"board": board}).data)

    # DELETE
    if request.method == "DELETE":

        ActivityService.log_board(
            board=board,
            actor=request.user,
            action="card.deleted",
            description=(f"Deleted card '{card.title}' " f"(#{card.card_number})."),
            old_value=card.title,
        )

        card.delete()

        return Response(status=204)

    # UPDATE

    old_values = {
        "title": card.title,
        "description": card.description,
        "priority": card.priority,
        "assignee": (card.assignee.display_name if card.assignee else None),
        "board_list": card.board_list.name,
        "sprint_number": card.sprint_number,
        "story_point": card.story_point,
        "due_date": (card.due_date.isoformat() if card.due_date else None),
        "is_archived": card.is_archived,
        "labels": sorted(card.labels.values_list("name", flat=True)),
    }

    serializer = CardSerializer(
        card,
        data=request.data,
        partial=request.method == "PATCH",
        context={"board": board},
    )

    serializer.is_valid(raise_exception=True)

    with transaction.atomic():

        updated = serializer.save()

        if (
            updated.board_list.list_type == BoardList.ListType.DONE
            and updated.completed_at is None
        ):
            updated.completed_at = timezone.now()
            updated.save(update_fields=["completed_at", "updated_at"])

        new_values = {
            "title": updated.title,
            "description": updated.description,
            "priority": updated.priority,
            "assignee": (updated.assignee.display_name if updated.assignee else None),
            "board_list": updated.board_list.name,
            "sprint_number": updated.sprint_number,
            "story_point": updated.story_point,
            "due_date": (updated.due_date.isoformat() if updated.due_date else None),
            "is_archived": updated.is_archived,
            "labels": sorted(updated.labels.values_list("name", flat=True)),
        }

        ActivityService.log_card_update(
            card=updated,
            actor=request.user,
            old_values=old_values,
            new_values=new_values,
        )

    return Response(CardSerializer(updated, context={"board": board}).data)


@extend_schema(methods=["GET"], tags=["Card Comments"], summary="List comments on a card", description="GET /api/boards/cards/{card_id}/comments/ — no request body; invalid or inaccessible card IDs return 404/403.", responses={200: CommentSerializer(many=True), 403: OpenApiResponse(description="User is not a board member."), 404: OpenApiResponse(description="Card not found.")}, examples=[OpenApiExample("Comments response", value=[{"id": 9, "user_id": 3, "display_name": "Aria", "content": "Verified the retry behavior.", "created_at": "2026-11-09T10:00:00Z", "updated_at": "2026-11-09T10:00:00Z"}], response_only=True, status_codes=["200"])])
@extend_schema(methods=["POST"], tags=["Card Comments"], summary="Add a comment to a card", description="POST /api/boards/cards/{card_id}/comments/.", request=CommentSerializer, responses={201: CommentSerializer, 400: OpenApiResponse(description="Invalid comment body."), 403: OpenApiResponse(description="User is not a board member."), 404: OpenApiResponse(description="Card not found.")}, examples=[OpenApiExample("Comment request", value={"content": "Verified the retry behavior."}, request_only=True), OpenApiExample("Invalid comment", value={"content": ["This field is required."]}, response_only=True, status_codes=["400"])])
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def card_comments(request, card_id):
    card, _, error = _card_access(request, card_id)
    if error:
        return error
    if request.method == "GET":
        return Response(CommentSerializer(card.comments.filter(deleted_at__isnull=True).select_related("user"), many=True).data)
    serializer = CommentSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    return Response(CommentSerializer(serializer.save(card=card, user=request.user)).data, status=201)


@extend_schema(tags=["Card Comments"], summary="Edit your comment", description="PATCH /api/boards/comments/{comment_id}/. Request body contains only content. The author can edit their comment; board owner/admin can moderate comments. Blank content returns 400.", request=CommentUpdateSerializer, responses={200: CommentSerializer, 400: OpenApiResponse(description="Comment text is required and cannot be blank."), 403: OpenApiResponse(description="User cannot edit this comment."), 404: OpenApiResponse(description="Comment not found.")}, examples=[OpenApiExample("Edit comment request", value={"content": "Corrected comment text."}, request_only=True), OpenApiExample("Edited comment response", value={"id": 9, "user_id": 3, "display_name": "Aria", "content": "Corrected comment text.", "created_at": "2026-11-09T10:00:00Z", "updated_at": "2026-11-09T10:30:00Z"}, response_only=True, status_codes=["200"]), OpenApiExample("Blank comment", value={"content": ["Comment cannot be empty."]}, response_only=True, status_codes=["400"])])
@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def comment_detail(request, comment_id):
    from boards.models import Comment, BoardMember

    try:
        comment = Comment.objects.select_related("card__board", "user").get(pk=comment_id, deleted_at__isnull=True)
    except Comment.DoesNotExist:
        return Response({"detail": "Comment not found."}, status=404)
    _, _, error = _card_access(request, comment.card_id)
    if error:
        return error
    board = comment.card.board
    is_admin = board.owner_id == request.user.pk or BoardMember.objects.filter(
        board=board, user=request.user, role=BoardMember.Role.ADMIN,
    ).exists()
    if comment.user_id != request.user.pk and not is_admin:
        return Response({"detail": "You cannot edit this comment."}, status=403)
    serializer = CommentUpdateSerializer(comment, data=request.data)
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return Response(CommentSerializer(comment).data)


@extend_schema(methods=["GET"], tags=["Card Labels"], summary="List labels on a board", description="GET /api/boards/{board_id}/card-labels/ — no request body.", responses={200: CardLabelSerializer(many=True), 403: OpenApiResponse(description="User is not a board member."), 404: OpenApiResponse(description="Board not found.")}, examples=[OpenApiExample("Labels", value=[{"id": 2, "name": "Frontend"}], response_only=True, status_codes=["200"])])
@extend_schema(methods=["POST"], tags=["Card Labels"], summary="Create a label on a board", description="POST /api/boards/{board_id}/card-labels/.", request=CardLabelSerializer, responses={201: CardLabelSerializer, 400: OpenApiResponse(description="Label name is invalid or duplicated."), 403: OpenApiResponse(description="Only owner/admin can manage labels."), 404: OpenApiResponse(description="Board not found.")}, examples=[OpenApiExample("Create label", value={"name": "Frontend"}, request_only=True), OpenApiExample("Label created", value={"id": 2, "name": "Frontend"}, response_only=True, status_codes=["201"]), OpenApiExample("Duplicate label", value={"name": ["This label already exists on the board."]}, response_only=True, status_codes=["400"])])
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def board_card_labels(request, board_id):
    board, error = _board_access(request, board_id, editable=request.method == "POST")
    if error:
        return error
    if request.method == "GET":
        return Response(CardLabelSerializer(board.card_labels.all(), many=True).data)
    serializer = CardLabelSerializer(data=request.data, context={"board": board})
    serializer.is_valid(raise_exception=True)
    return Response(CardLabelSerializer(serializer.save(board=board)).data, status=201)


@extend_schema(methods=["PATCH"], tags=["Card Labels"], summary="Rename a board label", description="PATCH /api/boards/{board_id}/card-labels/{label_id}/. Send the new label name; duplicate or blank names return 400.", request=CardLabelSerializer, responses={200: CardLabelSerializer, 400: OpenApiResponse(description="Invalid or duplicated label name."), 403: OpenApiResponse(description="Only owner/admin can manage labels."), 404: OpenApiResponse(description="Label not found." )}, examples=[OpenApiExample("Rename label", value={"name": "Backend"}, request_only=True), OpenApiExample("Renamed label", value={"id": 2, "name": "Backend"}, response_only=True, status_codes=["200"]), OpenApiExample("Invalid label name", value={"name": ["This label already exists on the board."]}, response_only=True, status_codes=["400"])])
@extend_schema(methods=["DELETE"], tags=["Card Labels"], summary="Delete a board label", description="DELETE /api/boards/{board_id}/card-labels/{label_id}/ — no request body; returns an empty 204 response.", responses={204: OpenApiResponse(description="Label deleted; empty response body."), 403: OpenApiResponse(description="Only owner/admin can manage labels."), 404: OpenApiResponse(description="Label not found.")})
@api_view(["PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def board_card_label_detail(request, board_id, label_id):
    board, error = _board_access(request, board_id, editable=True)
    if error:
        return error
    label = CardLabel.objects.filter(board=board, pk=label_id).first()
    if label is None:
        return Response({"detail": "Label not found."}, status=404)
    if request.method == "DELETE":
        label.delete()
        return Response(status=204)
    serializer = CardLabelSerializer(label, data=request.data, partial=True, context={"board": board})
    serializer.is_valid(raise_exception=True)
    return Response(CardLabelSerializer(serializer.save()).data)


@extend_schema(methods=["GET"], tags=["Card Checklists"], summary="Get a card checklist", description="GET /api/boards/cards/{card_id}/checklist/ — no request body; returns null when the card has no checklist.", responses={200: CardChecklistSerializer, 403: OpenApiResponse(description="User is not a board member."), 404: OpenApiResponse(description="Card not found.")}, examples=[OpenApiExample("Checklist response", value={"id": 15, "title": "Verification", "items": [{"id": 21, "content": "Run retry tests", "story_point": 1, "is_completed": False, "position": 0, "completed_by_user": None, "completed_at": None, "created_at": "2026-11-09T10:00:00Z"}], "created_at": "2026-11-09T10:00:00Z"}, response_only=True, status_codes=["200"]), OpenApiExample("No checklist", value=None, response_only=True, status_codes=["200"])])
@extend_schema(methods=["POST"], tags=["Card Checklists"], summary="Create a card checklist", description="POST /api/boards/cards/{card_id}/checklist/. Creates the card's only checklist. Send title only; add items through the checklist item endpoint.", request=CardChecklistSerializer, responses={201: CardChecklistSerializer, 400: OpenApiResponse(description="Invalid checklist title."), 403: OpenApiResponse(description="Only owner/admin can manage checklists."), 404: OpenApiResponse(description="Card not found."), 409: OpenApiResponse(description="Card already has a checklist.")}, examples=[OpenApiExample("Create checklist", value={"title": "Verification"}, request_only=True), OpenApiExample("Checklist created", value={"id": 15, "title": "Verification", "items": [], "created_at": "2026-11-09T10:00:00Z"}, response_only=True, status_codes=["201"]), OpenApiExample("Invalid title", value={"title": ["This field may not be blank."]}, response_only=True, status_codes=["400"])])
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def card_checklist(request, card_id):
    card, _, error = _card_access(request, card_id, editable=request.method == "POST")
    if error:
        return error
    checklist = CardChecklist.objects.filter(card=card).first()
    if request.method == "GET":
        return Response(CardChecklistSerializer(checklist).data if checklist else None)
    if checklist:
        return Response({"detail": "This card already has a checklist."}, status=409)
    serializer = CardChecklistSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    checklist = serializer.save(card=card, created_by_user=request.user)
    return Response(CardChecklistSerializer(checklist).data, status=201)


@extend_schema(methods=["PATCH"], tags=["Card Checklists"], summary="Rename a checklist", description="PATCH /api/boards/checklists/{checklist_id}/ — send title only; blank title returns 400.", request=CardChecklistSerializer, responses={200: CardChecklistSerializer, 400: OpenApiResponse(description="Invalid title."), 403: OpenApiResponse(description="Only owner/admin can manage checklists."), 404: OpenApiResponse(description="Checklist not found.")}, examples=[OpenApiExample("Rename checklist", value={"title": "QA checks"}, request_only=True), OpenApiExample("Checklist renamed", value={"id": 15, "title": "QA checks", "items": [], "created_at": "2026-11-09T10:00:00Z"}, response_only=True, status_codes=["200"]), OpenApiExample("Invalid title", value={"title": ["This field may not be blank."]}, response_only=True, status_codes=["400"])])
@extend_schema(methods=["DELETE"], tags=["Card Checklists"], summary="Delete a checklist", description="DELETE /api/boards/checklists/{checklist_id}/ — no request body; returns an empty 204 response.", responses={204: OpenApiResponse(description="Checklist deleted; empty response body."), 403: OpenApiResponse(description="Only owner/admin can manage checklists."), 404: OpenApiResponse(description="Checklist not found.")})
@api_view(["PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def card_checklist_detail(request, checklist_id):
    try:
        checklist = CardChecklist.objects.select_related("card").get(pk=checklist_id)
    except CardChecklist.DoesNotExist:
        return Response({"detail": "Checklist not found."}, status=404)
    _, _, error = _card_access(request, checklist.card_id, editable=True)
    if error:
        return error
    if request.method == "DELETE":
        checklist.delete()
        return Response(status=204)
    serializer = CardChecklistSerializer(checklist, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    return Response(CardChecklistSerializer(serializer.save()).data)


@extend_schema(methods=["GET"], tags=["Card Checklists"], summary="List checklist items", description="GET /api/boards/checklists/{checklist_id}/items/ — no request body.", responses={200: ChecklistItemSerializer(many=True), 403: OpenApiResponse(description="User is not a board member."), 404: OpenApiResponse(description="Checklist not found.")}, examples=[OpenApiExample("Checklist items", value=[{"id": 21, "content": "Run retry tests", "story_point": 1, "is_completed": False, "position": 0}], response_only=True, status_codes=["200"])])
@extend_schema(methods=["POST"], tags=["Card Checklists"], summary="Add a checklist item", description="POST /api/boards/checklists/{checklist_id}/items/. Position is assigned automatically.", request=ChecklistItemSerializer, responses={201: ChecklistItemSerializer, 400: OpenApiResponse(description="Invalid checklist item."), 403: OpenApiResponse(description="Only owner/admin can add items."), 404: OpenApiResponse(description="Checklist not found.")}, examples=[OpenApiExample("Create item", value={"content": "Run retry tests", "story_point": 1}, request_only=True), OpenApiExample("Item created", value={"id": 21, "content": "Run retry tests", "story_point": 1, "is_completed": False, "position": 0}, response_only=True, status_codes=["201"]), OpenApiExample("Invalid story point", value={"story_point": ["Ensure this value is greater than or equal to 1."]}, response_only=True, status_codes=["400"])])
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def checklist_items(request, checklist_id):
    try:
        checklist = CardChecklist.objects.select_related("card").get(pk=checklist_id)
    except CardChecklist.DoesNotExist:
        return Response({"detail": "Checklist not found."}, status=404)
    _, _, error = _card_access(request, checklist.card_id, editable=request.method == "POST")
    if error:
        return error
    if request.method == "GET":
        return Response(ChecklistItemSerializer(checklist.items.all(), many=True).data)
    serializer = ChecklistItemSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    if "position" not in serializer.validated_data:
        last = checklist.items.aggregate(value=Max("position"))["value"]
        serializer.validated_data["position"] = last + 1 if last is not None else 0
    return Response(ChecklistItemSerializer(serializer.save(checklist=checklist, created_by_user=request.user)).data, status=201)


@extend_schema(methods=["GET"], tags=["Card Checklists"], summary="Get a checklist item", description="GET /api/boards/checklist-items/{item_id}/ — no request body; invalid or inaccessible IDs return 404/403.", responses={200: ChecklistItemSerializer, 403: OpenApiResponse(description="User is not a board member."), 404: OpenApiResponse(description="Item not found.")}, examples=[OpenApiExample("Checklist item", value={"id": 21, "content": "Run retry tests", "story_point": 1, "is_completed": False, "position": 0, "completed_by_user": None, "completed_at": None, "created_at": "2026-11-09T10:00:00Z"}, response_only=True, status_codes=["200"])])
@extend_schema(methods=["PATCH"], tags=["Card Checklists"], summary="Update a checklist item", description="PATCH /api/boards/checklist-items/{item_id}/. Owner/admin can edit item details; a board member may send only is_completed to mark it done or reopen it. Invalid values return 400.", request=ChecklistItemSerializer, responses={200: ChecklistItemSerializer, 400: OpenApiResponse(description="Invalid checklist item data."), 403: OpenApiResponse(description="User cannot edit item details."), 404: OpenApiResponse(description="Item not found.")}, examples=[OpenApiExample("Complete an item", value={"is_completed": True}, request_only=True), OpenApiExample("Updated checklist item", value={"id": 21, "content": "Run retry tests", "story_point": 1, "is_completed": True, "position": 0, "completed_by_user": 3, "completed_at": "2026-11-09T10:30:00Z", "created_at": "2026-11-09T10:00:00Z"}, response_only=True, status_codes=["200"]), OpenApiExample("Invalid story points", value={"story_point": ["Ensure this value is greater than or equal to 1."]}, response_only=True, status_codes=["400"])])
@extend_schema(methods=["DELETE"], tags=["Card Checklists"], summary="Delete a checklist item", description="DELETE /api/boards/checklist-items/{item_id}/ — no request body; returns an empty 204 response.", responses={204: OpenApiResponse(description="Item deleted; empty response body."), 403: OpenApiResponse(description="Only owner/admin can delete items."), 404: OpenApiResponse(description="Item not found.")})
@api_view(["GET", "PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def checklist_item_detail(request, item_id):
    try:
        item = ChecklistItem.objects.select_related("checklist__card").get(pk=item_id)
    except ChecklistItem.DoesNotExist:
        return Response({"detail": "Checklist item not found."}, status=404)
    card = item.checklist.card
    completion_only = request.method == "PATCH" and set(request.data.keys()) == {"is_completed"}
    _, _, error = _card_access(request, card.pk, editable=request.method != "GET" and not completion_only)
    if error:
        return error
    if request.method == "GET":
        return Response(ChecklistItemSerializer(item).data)
    if request.method == "DELETE":
        item.delete()
        return Response(status=204)
    was_completed = item.is_completed
    serializer = ChecklistItemSerializer(item, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    item = serializer.save()
    if item.is_completed and not was_completed:
        item.completed_by_user = request.user
        item.completed_at = timezone.now()
    elif not item.is_completed:
        item.completed_by_user = None
        item.completed_at = None
    item.save(update_fields=["completed_by_user", "completed_at", "updated_at"])
    return Response(ChecklistItemSerializer(item).data)

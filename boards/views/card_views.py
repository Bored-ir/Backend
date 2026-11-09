from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from boards.models import Board, BoardList, Card, CardLabel, CardChecklist, ChecklistItem
from boards.serializers.card_serializers import (
    CardSerializer, CardLabelSerializer, CardChecklistSerializer, ChecklistItemSerializer, CommentSerializer,
)
from boards.services.board_service import BoardService


def _board_access(request, board_id, editable=False):
    try:
        board = (BoardService.get_editable_board if editable else BoardService.get_accessible_board)(request.user, board_id)
    except Board.DoesNotExist:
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


@extend_schema(tags=["Cards"], summary="List or create cards in a board", request=CardSerializer,
               responses={200: CardSerializer(many=True), 201: CardSerializer})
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
        locked_board.next_card_number += 1
        locked_board.save(update_fields=["next_card_number"])
    return Response(CardSerializer(card, context={"board": board}).data, status=201)


@extend_schema(tags=["Cards"], summary="Get, update, or delete a card", request=CardSerializer)
@api_view(["GET", "PATCH", "PUT", "DELETE"])
@permission_classes([IsAuthenticated])
def card_detail(request, card_id):
    card, board, error = _card_access(request, card_id)
    if error:
        return error
    if request.method == "GET":
        return Response(CardSerializer(card, context={"board": board}).data)
    if request.method == "DELETE":
        card.delete()
        return Response(status=204)
    serializer = CardSerializer(card, data=request.data, partial=request.method == "PATCH", context={"board": board})
    serializer.is_valid(raise_exception=True)
    with transaction.atomic():
        updated = serializer.save()
        if updated.board_list.list_type == BoardList.ListType.DONE and updated.completed_at is None:
            updated.completed_at = timezone.now()
            updated.save(update_fields=["completed_at", "updated_at"])
    return Response(CardSerializer(updated, context={"board": board}).data)


@extend_schema(tags=["Card Comments"], summary="List or add comments to a card", request=CommentSerializer)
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


@extend_schema(tags=["Card Labels"], summary="List or create labels for a board", request=CardLabelSerializer)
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


@extend_schema(methods=["PATCH"], tags=["Card Labels"], summary="Rename a board label", request=CardLabelSerializer)
@extend_schema(methods=["DELETE"], tags=["Card Labels"], summary="Delete a board label")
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


@extend_schema(methods=["GET"], tags=["Card Checklists"], summary="Get a card checklist", responses={200: CardChecklistSerializer})
@extend_schema(methods=["POST"], tags=["Card Checklists"], summary="Create the card's single checklist", request=CardChecklistSerializer, responses={201: CardChecklistSerializer})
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


@extend_schema(methods=["PATCH"], tags=["Card Checklists"], summary="Rename a checklist", request=CardChecklistSerializer)
@extend_schema(methods=["DELETE"], tags=["Card Checklists"], summary="Delete a checklist")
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


@extend_schema(methods=["GET"], tags=["Card Checklists"], summary="List checklist items", responses={200: ChecklistItemSerializer(many=True)})
@extend_schema(methods=["POST"], tags=["Card Checklists"], summary="Add a checklist item", request=ChecklistItemSerializer, responses={201: ChecklistItemSerializer})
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


@extend_schema(methods=["GET"], tags=["Card Checklists"], summary="Get a checklist item", responses={200: ChecklistItemSerializer})
@extend_schema(methods=["PATCH"], tags=["Card Checklists"], summary="Update a checklist item", request=ChecklistItemSerializer)
@extend_schema(methods=["DELETE"], tags=["Card Checklists"], summary="Delete a checklist item")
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

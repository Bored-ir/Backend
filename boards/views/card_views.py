from django.db import transaction
from django.contrib.auth import get_user_model
from django.db.models import Max
from django.http import FileResponse
from django.utils import timezone
from drf_spectacular.utils import OpenApiExample, OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from boards.models import (
    Board,
    BoardList,
    BoardMember,
    Card,
    CardAttachment,
    CardLabel,
    CardChecklist,
    ChecklistItem,
)
from boards.serializers.card_serializers import (
    CardSerializer,
    CardAttachmentSerializer,
    CardAttachmentUploadSerializer,
    CardLabelSerializer,
    CardChecklistSerializer,
    ChecklistItemSerializer,
    CommentSerializer, CommentUpdateSerializer,
)
from boards.services.board_service import BoardService
from boards.services.board_cache import BoardCache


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
    if (
        request.method != "GET"
        and board.is_public
        and board.owner_id != request.user.pk
        and not BoardMember.objects.filter(board=board, user=request.user).exists()
    ):
        return None, Response(
            {"detail": "Public boards are read-only for non-members."},
            status=403,
        )
    return board, None


def _card_access(request, card_id, editable=False):
    try:
        card = Card.objects.select_related("board", "board_list").prefetch_related("assignees").get(pk=card_id)
    except Card.DoesNotExist:
        return None, None, Response({"detail": "Card not found."}, status=404)
    board, error = _board_access(request, card.board_id, editable=editable)
    if error:
        return None, None, error
    return card, board, None


@extend_schema(
    methods=["GET"],
    tags=["Card Attachments"],
    summary="List attachments on a card",
    description="Returns attachment metadata for a card the authenticated user can access.",
    responses={
        200: CardAttachmentSerializer(many=True),
        403: OpenApiResponse(description="User is not a member of the card's board."),
        404: OpenApiResponse(description="Card not found."),
    },
    examples=[OpenApiExample(
        "Attachments",
        value=[{
            "id": 12,
            "original_name": "design.png",
            "content_type": "image/png",
            "file_size": 48231,
            "uploaded_by_id": 5,
            "uploaded_at": "2026-11-24T10:00:00Z",
            "download_url": "/api/boards/attachments/12/download/",
        }],
        response_only=True,
        status_codes=["200"],
    )],
)
@extend_schema(
    methods=["POST"],
    tags=["Card Attachments"],
    summary="Upload multiple attachments to a card",
    description=(
        "Upload 1 to 10 files in one multipart/form-data request using the "
        "repeated field `files`. Each file may be up to 10 MB and the total "
        "request may be up to 50 MB. The response contains all created "
        "attachments. Each includes an authenticated download endpoint; the "
        "client can reference it from Markdown and fetch it using its auth token."
    ),
    request=CardAttachmentUploadSerializer,
    responses={
        201: CardAttachmentSerializer(many=True),
        400: OpenApiResponse(description="Missing or invalid files, too many files, or file size limit exceeded."),
        403: OpenApiResponse(description="User is not a member of the card's board."),
        404: OpenApiResponse(description="Card not found."),
    },
    examples=[
        OpenApiExample(
            "Uploaded attachments",
            value=[{
                "id": 12,
                "original_name": "design.png",
                "content_type": "image/png",
                "file_size": 48231,
                "uploaded_by_id": 5,
                "uploaded_at": "2026-11-24T10:00:00Z",
                "download_url": "/api/boards/attachments/12/download/",
            }],
            response_only=True,
            status_codes=["201"],
        ),
        OpenApiExample(
            "File is too large",
            value={"files": {"0": ["File size must not exceed 10 MB."]}},
            response_only=True,
            status_codes=["400"],
        ),
    ],
)
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def card_attachments(request, card_id):
    card, _, error = _card_access(request, card_id)
    if error:
        return error

    if request.method == "GET":
        return Response(BoardCache.remember_board_response(
            board_id=card.board_id,
            user_id=request.user.pk,
            endpoint="card-attachments",
            parameters={"card_id": card.pk},
            loader=lambda: CardAttachmentSerializer(
                card.attachments.select_related("uploaded_by").all(), many=True
            ).data,
        ))

    serializer = CardAttachmentUploadSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    created_attachments = []
    try:
        with transaction.atomic():
            for uploaded_file in serializer.validated_data["files"]:
                original_name = uploaded_file.name.replace("\\", "/").rsplit("/", 1)[-1][:255]
                attachment = CardAttachment(
                    card=card,
                    original_name=original_name or "attachment",
                    content_type=(getattr(uploaded_file, "content_type", "") or "")[:255],
                    file_size=uploaded_file.size,
                    uploaded_by=request.user,
                )
                attachment.file.save(original_name or "attachment", uploaded_file, save=False)
                try:
                    attachment.save()
                except Exception:
                    attachment.file.delete(save=False)
                    raise
                created_attachments.append(attachment)
                ActivityService.log_card_event(
                    card=card,
                    actor=request.user,
                    action="card.attachment.uploaded",
                    description=f"Uploaded attachment '{attachment.original_name}' to card '{card.title}'.",
                    field_name="attachment",
                    new_value=attachment.original_name,
                )
    except Exception:
        for attachment in created_attachments:
            attachment.file.delete(save=False)
        raise

    return Response(CardAttachmentSerializer(created_attachments, many=True).data, status=201)


@extend_schema(
    tags=["Card Attachments"],
    summary="Download a card attachment",
    description="Downloads an attachment after verifying the user can access its card's board.",
    responses={
        200: OpenApiResponse(description="Attachment file stream."),
        403: OpenApiResponse(description="User is not a member of the card's board."),
        404: OpenApiResponse(description="Attachment not found."),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def card_attachment_download(request, attachment_id):
    attachment = CardAttachment.objects.select_related("card").filter(pk=attachment_id).first()
    if attachment is None:
        return Response({"detail": "Attachment not found."}, status=404)
    _, _, error = _card_access(request, attachment.card_id)
    if error:
        return error

    response = FileResponse(
        attachment.file.open("rb"),
        as_attachment=True,
        filename=attachment.original_name,
        content_type=attachment.content_type or "application/octet-stream",
    )
    response["X-Content-Type-Options"] = "nosniff"
    return response


@extend_schema(
    tags=["Card Attachments"],
    summary="Delete a card attachment",
    description="The uploader or a board owner/admin may delete an attachment.",
    responses={
        204: OpenApiResponse(description="Attachment deleted; empty response body."),
        403: OpenApiResponse(description="User cannot delete this attachment."),
        404: OpenApiResponse(description="Attachment not found."),
    },
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def card_attachment_detail(request, attachment_id):
    attachment = CardAttachment.objects.select_related("card__board").filter(pk=attachment_id).first()
    if attachment is None:
        return Response({"detail": "Attachment not found."}, status=404)
    _, board, error = _card_access(request, attachment.card_id)
    if error:
        return error
    is_admin = board.owner_id == request.user.pk or BoardMember.objects.filter(
        board=board,
        user=request.user,
        role=BoardMember.Role.ADMIN,
    ).exists()
    if attachment.uploaded_by_id != request.user.pk and not is_admin:
        return Response({"detail": "You cannot delete this attachment."}, status=403)

    with transaction.atomic():
        ActivityService.log_card_event(
            card=attachment.card,
            actor=request.user,
            action="card.attachment.deleted",
            description="Deleted an attachment.",
            field_name="attachment",
        )
        attachment.delete()
    return Response(status=204)


def _persist_card_order(cards):
    """Store zero-based positions for an already ordered list of cards."""
    now = timezone.now()
    for position, card in enumerate(cards):
        card.position = position
        card.updated_at = now
    if cards:
        Card.objects.bulk_update(cards, ["position", "updated_at"])


@extend_schema(methods=["GET"], tags=["Cards"], summary="List cards in a board", description="GET /api/boards/{board_id}/cards/ — returns cards the user can access. Set assigned_to_me=true to return cards assigned to the authenticated user. No request body.", parameters=[OpenApiParameter("list_id", int, required=False, location=OpenApiParameter.QUERY, description="Optional board-list ID to filter cards."), OpenApiParameter("assigned_to_me", bool, required=False, location=OpenApiParameter.QUERY, description="When true, return only cards assigned to the authenticated user; defaults to false.")], responses={200: CardSerializer(many=True), 400: OpenApiResponse(description="Invalid list_id or assigned_to_me filter."), 403: OpenApiResponse(description="User is not a board member."), 404: OpenApiResponse(description="Board not found.")}, examples=[OpenApiExample("Card list response", value=[{"id": 18, "board_id": 3, "card_number": 4, "board_list_id": 7, "title": "Implement retries", "description": "", "priority": "medium", "assignees": [], "labels": [], "sprint_number": 1, "story_point": None, "position": 0, "due_date": None, "completed_at": None, "is_archived": False, "checklists": [], "attachments": []}], response_only=True, status_codes=["200"]), OpenApiExample("Invalid list filter", value={"list_id": ["Choose a list from this board."]}, response_only=True, status_codes=["400"])])
@extend_schema(
    methods=["POST"],
    tags=["Cards"],
    summary="Create a card in a board",
    description=(
        "POST /api/boards/{board_id}/cards/. Required: board_list_id and title. "
        "All writable card fields are accepted: description, priority, assignee_ids, "
        "label_ids, sprint_number, story_point, position, due_date, is_archived, and "
        "is_completed. is_completed is independent of the card's list. "
        "assignee_ids is a list of the board owner's or board members' user IDs; "
        "omit it for an unassigned card or pass an empty list. "
        "position is a zero-based insertion index; if omitted, the card is appended. "
        "Omitted optional values use their defaults; omitted sprint_number uses "
        "the board's current sprint. Card number, creator, and completed_at are "
        "managed by the server. Create a checklist separately."
    ),
    request=CardSerializer,
    responses={
        201: CardSerializer,
        400: OpenApiResponse(description="Invalid card data or a related object from another board."),
        403: OpenApiResponse(description="User is not a board member."),
        404: OpenApiResponse(description="Board not found."),
    },
    examples=[
        OpenApiExample(
            "Create card with all writable fields",
            value={
                "board_list_id": 7,
                "title": "Implement retries",
                "description": "Add exponential backoff for failed webhook deliveries.",
                "priority": "high",
                "assignee_ids": [5, 8],
                "label_ids": [2],
                "sprint_number": 2,
                "story_point": 5,
                "position": 0,
                "due_date": "2026-11-18T17:00:00Z",
                "is_archived": False,
            },
            request_only=True,
        ),
        OpenApiExample(
            "Card created",
            value={
                "id": 18,
                "board_id": 3,
                "card_number": 4,
                "board_list_id": 7,
                "title": "Implement retries",
                "description": "Add exponential backoff for failed webhook deliveries.",
                "priority": "high",
                "assignees": [{"id": 5, "display_name": "Aria"}, {"id": 8, "display_name": "Nima"}],
                "labels": [{"id": 2, "name": "Backend"}],
                "sprint_number": 2,
                "story_point": 5,
                "position": 0,
                "due_date": "2026-11-18T17:00:00Z",
                "completed_at": None,
                "is_archived": False,
                "checklists": [],
                "attachments": [],
            },
            response_only=True,
            status_codes=["201"],
        ),
        OpenApiExample(
            "Invalid card data",
            value={"board_list_id": ["Choose a list from this board."]},
            response_only=True,
            status_codes=["400"],
        ),
    ],
)

@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def board_cards(request, board_id):
    board, error = _board_access(request, board_id)
    if error:
        return error

    # GET: List cards
    if request.method == "GET":
        list_id = request.query_params.get("list_id")

        if list_id:
            try:
                list_id = int(list_id)
            except (TypeError, ValueError):
                return Response(
                    {"list_id": ["Enter a valid integer."]},
                    status=400,
                )

            if not BoardList.objects.filter(
                pk=list_id,
                board=board,
            ).exists():
                return Response(
                    {"list_id": ["Choose a list from this board."]},
                    status=400,
                )

        assigned_to_me = request.query_params.get(
            "assigned_to_me", "false"
        ).lower()

        if assigned_to_me not in {"true", "false"}:
            return Response(
                {"assigned_to_me": ["Use 'true' or 'false'."]},
                status=400,
            )

        def load_cards():
            cards = (
                Card.objects
                .filter(board=board)
                .select_related("board_list")
                .prefetch_related(
                    "assignees",
                    "labels",
                    "checklists__items",
                    "attachments",
                )
            )
            if list_id:
                cards = cards.filter(board_list_id=list_id)
            if assigned_to_me == "true":
                cards = cards.filter(assignees=request.user)
            return CardSerializer(cards, many=True, context={"board": board}).data

        return Response(BoardCache.remember_board_response(
            board_id=board.pk,
            user_id=request.user.pk,
            endpoint="cards",
            parameters={
                "list_id": list_id,
                "assigned_to_me": assigned_to_me == "true",
            },
            loader=load_cards,
        ))

    # POST: Create card
    serializer = CardSerializer(
        data=request.data,
        context={"board": board},
    )
    serializer.is_valid(raise_exception=True)

    with transaction.atomic():

        # Lock the board to prevent concurrent card creations
        locked_board = (
            Board.objects
            .select_for_update()
            .get(pk=board.pk)
        )

        board_list = (
            BoardList.objects
            .select_for_update()
            .get(
                pk=serializer.validated_data["board_list"].pk,
                board=locked_board,
            )
        )

        # Get existing cards in this list for position management
        ordered_cards = list(
            Card.objects
            .select_for_update()
            .filter(board_list=board_list)
            .order_by("position", "id")
        )

        position = serializer.validated_data.get(
            "position",
            len(ordered_cards),
        )

        if position > len(ordered_cards):
            return Response(
                {
                    "position": [
                        f"Choose a position from 0 to {len(ordered_cards)}."
                    ]
                },
                status=400,
            )

        # Generate the next unique card number across the entire board
        max_card_number = (
            Card.objects
            .filter(board=locked_board)
            .aggregate(max_number=Max("card_number"))["max_number"]
            or 0
        )

        card_number = max_card_number + 1

        # Create the card
        card = serializer.save(
            board=locked_board,
            board_list=board_list,
            card_number=card_number,
            created_by_user=request.user,
            position=position,
            sprint_number=(
                serializer.validated_data.get("sprint_number")
                or locked_board.current_sprint_number
            ),
        )

        # Update card positions
        ordered_cards.insert(position, card)
        _persist_card_order(ordered_cards)

        # Log activity
        ActivityService.log_card_event(
            card=card,
            actor=request.user,
            action="card.created",
            description=f"Created card '{card.title}'.",
            new_value=card.title,
        )

        # Keep the board counter synchronized
        locked_board.next_card_number = card_number + 1
        locked_board.save(update_fields=["next_card_number"])

    return Response(
        CardSerializer(
            card,
            context={"board": board},
        ).data,
        status=201,
    )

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
                "assignees": [],
                "labels": [],
                "sprint_number": 1,
                "story_point": None,
                "position": 0,
                "due_date": None,
                "completed_at": None,
                "is_archived": False,
                "checklists": [],
                "attachments": [],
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
    description=(
        "PATCH or PUT /api/boards/cards/{card_id}/. Writable fields: board_list_id, "
        "title, description, priority, assignee_ids, label_ids, sprint_number, "
        "story_point, position, due_date, is_archived, and is_completed. "
        "is_completed is independent of the card's list. position is a zero-based "
        "assignee_ids is a list of owner/member user IDs; on PATCH omission preserves "
        "the current assignees and an empty list clears them. "
        "index in the destination list. When moving to another list without a "
        "position, the card is appended; PATCH updates only supplied fields. "
        "PUT accepts the complete writable representation. Card number, creator, "
        "and completed_at are managed by the server. Checklist is managed through "
        "its separate endpoint."
    ),
    request=CardSerializer,
    responses={
        200: CardSerializer,
        400: OpenApiResponse(description="Invalid card data."),
        403: OpenApiResponse(description="User is not a board member."),
        404: OpenApiResponse(description="Card not found."),
    },
    examples=[
        OpenApiExample(
            "Update all writable card fields",
            value={
                "board_list_id": 7,
                "title": "Implement retries",
                "description": "Add exponential backoff for failed webhook deliveries.",
                "priority": "high",
                "assignee_ids": [5, 8],
                "label_ids": [2],
                "sprint_number": 2,
                "story_point": 5,
                "position": 0,
                "due_date": "2026-11-18T17:00:00Z",
                "is_archived": False,
            },
            request_only=True,
        ),
        OpenApiExample(
            "Put card request",
            value={
                "board_list_id": 7,
                "title": "Implement retries",
                "description": "Add exponential backoff for failed webhook deliveries.",
                "priority": "high",
                "assignee_ids": [5, 8],
                "label_ids": [2],
                "sprint_number": 2,
                "story_point": 5,
                "position": 0,
                "due_date": "2026-11-18T17:00:00Z",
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
                "title": "Implement retries",
                "description": "Add exponential backoff for failed webhook deliveries.",
                "priority": "high",
                "assignees": [{"id": 5, "display_name": "Aria"}, {"id": 8, "display_name": "Nima"}],
                "labels": [{"id": 2, "name": "Backend"}],
                "sprint_number": 2,
                "story_point": 5,
                "position": 0,
                "due_date": "2026-11-18T17:00:00Z",
                "completed_at": None,
                "is_archived": False,
                "checklists": [],
                "attachments": [],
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
        return Response(BoardCache.remember_board_response(
            board_id=board.pk,
            user_id=request.user.pk,
            endpoint="card-detail",
            parameters={"card_id": card.pk},
            loader=lambda: CardSerializer(card, context={"board": board}).data,
        ))

    # DELETE
    if request.method == "DELETE":

        with transaction.atomic():
            ActivityService.log_card_event(
                card=card,
                actor=request.user,
                action="card.deleted",
                description="Deleted a card.",
            )
            card.delete()

        return Response(status=204)

    # UPDATE
    serializer = CardSerializer(
        card,
        data=request.data,
        partial=request.method == "PATCH",
        context={"board": board},
    )

    serializer.is_valid(raise_exception=True)

    with transaction.atomic():
        Board.objects.select_for_update().get(pk=board.pk)
        locked_card = Card.objects.select_for_update().select_related(
            "board_list",
        ).get(pk=card.pk)
        serializer.instance = locked_card

        source_list_id = locked_card.board_list_id
        requested_list = serializer.validated_data.get("board_list", locked_card.board_list)
        list_ids = sorted({source_list_id, requested_list.pk})
        locked_lists = {
            item.pk: item
            for item in BoardList.objects.select_for_update()
            .filter(pk__in=list_ids, board=board)
            .order_by("pk")
        }
        if len(locked_lists) != len(list_ids):
            return Response(
                {"board_list_id": ["Choose a list from this board."]},
                status=400,
            )
        source_list = locked_lists[source_list_id]
        destination_list = locked_lists[requested_list.pk]
        source_cards = list(
            Card.objects.select_for_update()
            .filter(board_list=source_list)
            .order_by("position", "id")
        )
        source_remaining = [item for item in source_cards if item.pk != locked_card.pk]
        is_moving_lists = source_list.pk != destination_list.pk
        requested_position = serializer.validated_data.get("position")
        should_reorder = is_moving_lists or requested_position is not None

        if is_moving_lists:
            destination_cards = list(
                Card.objects.select_for_update()
                .filter(board_list=destination_list)
                .order_by("position", "id")
            )
            target_position = (
                len(destination_cards)
                if requested_position is None
                else requested_position
            )
            if target_position > len(destination_cards):
                return Response(
                    {"position": [f"Choose a position from 0 to {len(destination_cards)}."]},
                    status=400,
                )
            destination_cards.insert(target_position, locked_card)
        elif should_reorder:
            target_position = requested_position
            if target_position > len(source_remaining):
                return Response(
                    {"position": [f"Choose a position from 0 to {len(source_remaining)}."]},
                    status=400,
                )
            source_remaining.insert(target_position, locked_card)
            destination_cards = source_remaining

        old_values = {
            "title": locked_card.title,
            "description": locked_card.description,
            "priority": locked_card.priority,
            "assignee": sorted(locked_card.assignees.values_list("pk", flat=True)),
            "board_list": locked_card.board_list_id,
            "position": locked_card.position,
            "sprint_number": locked_card.sprint_number,
            "story_point": locked_card.story_point,
            "is_completed": locked_card.is_completed,
            "due_date": (locked_card.due_date.isoformat() if locked_card.due_date else None),
            "is_archived": locked_card.is_archived,
            "labels": sorted(locked_card.labels.values_list("name", flat=True)),
        }

        if should_reorder:
            updated = serializer.save(
                board_list=destination_list,
                position=target_position,
            )
            _persist_card_order(source_remaining)
            if is_moving_lists:
                _persist_card_order(destination_cards)
        else:
            updated = serializer.save()

        new_values = {
            "title": updated.title,
            "description": updated.description,
            "priority": updated.priority,
            "assignee": sorted(updated.assignees.values_list("pk", flat=True)),
            "board_list": updated.board_list_id,
            "position": updated.position,
            "sprint_number": updated.sprint_number,
            "story_point": updated.story_point,
            "is_completed": updated.is_completed,
            "due_date": (updated.due_date.isoformat() if updated.due_date else None),
            "is_archived": updated.is_archived,
            "labels": sorted(updated.labels.values_list("name", flat=True)),
        }

        ActivityService.log_card_update(
            card=updated,
            actor=request.user,
            old_values=old_values,
            new_values=new_values,
            list_names={source_list.pk: source_list.name, destination_list.pk: destination_list.name},
            assignee_names=dict(get_user_model().objects.filter(
                pk__in=set(old_values["assignee"]) | set(new_values["assignee"])
            ).values_list("pk", "display_name")),
        )

    return Response(CardSerializer(updated, context={"board": board}).data)


@extend_schema(methods=["GET"], tags=["Card Comments"], summary="List comments on a card", description="GET /api/boards/cards/{card_id}/comments/ — no request body; comment content is returned as raw Markdown text without HTML rendering; invalid or inaccessible card IDs return 404/403.", responses={200: CommentSerializer(many=True), 403: OpenApiResponse(description="User is not a board member."), 404: OpenApiResponse(description="Card not found.")}, examples=[OpenApiExample("Comments response", value=[{"id": 9, "user_id": 3, "display_name": "Aria", "content": "Verified the **retry** behavior.", "created_at": "2026-11-09T10:00:00Z", "updated_at": "2026-11-09T10:00:00Z"}], response_only=True, status_codes=["200"])])
@extend_schema(methods=["POST"], tags=["Card Comments"], summary="Add a comment to a card", description="POST /api/boards/cards/{card_id}/comments/. Send content as raw Markdown text; the API stores and returns it without rendering it to HTML.", request=CommentSerializer, responses={201: CommentSerializer, 400: OpenApiResponse(description="Invalid comment body."), 403: OpenApiResponse(description="User is not a board member."), 404: OpenApiResponse(description="Card not found.")}, examples=[OpenApiExample("Comment request", value={"content": "Verified the **retry** behavior."}, request_only=True), OpenApiExample("Invalid comment", value={"content": ["This field is required."]}, response_only=True, status_codes=["400"])])
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def card_comments(request, card_id):
    card, _, error = _card_access(request, card_id)
    if error:
        return error
    if request.method == "GET":
        return Response(BoardCache.remember_board_response(
            board_id=card.board_id,
            user_id=request.user.pk,
            endpoint="card-comments",
            parameters={"card_id": card.pk},
            loader=lambda: CommentSerializer(
                card.comments.filter(deleted_at__isnull=True).select_related("user"),
                many=True,
            ).data,
        ))
    serializer = CommentSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    with transaction.atomic():
        comment = serializer.save(
            card=card,
            user=request.user,
        )

        ActivityService.log_card_event(
            card=card,
            actor=request.user,
            action="card.comment.created",
            description=f"Added a comment to card '{card.title}'.",
            field_name="comment",
            new_value=comment.content,
        )

    return Response(
        CommentSerializer(comment).data,
        status=201,
    )


@extend_schema(
    tags=["Card Comments"],
    summary="Edit your comment",
    description="PATCH /api/boards/comments/{comment_id}/. Request body contains only content as raw Markdown text; the API stores and returns it without rendering it to HTML. The author can edit their comment; board owner/admin can moderate comments. Blank content returns 400.",
    request=CommentUpdateSerializer,
    responses={
        200: CommentSerializer,
        400: OpenApiResponse(
            description="Comment text is required and cannot be blank."
        ),
        403: OpenApiResponse(description="User cannot edit this comment."),
        404: OpenApiResponse(description="Comment not found."),
    },
    examples=[
        OpenApiExample(
            "Edit comment request",
            value={"content": "Corrected **comment** text."},
            request_only=True,
        ),
        OpenApiExample(
            "Edited comment response",
            value={
                "id": 9,
                "user_id": 3,
                "display_name": "Aria",
                "content": "Corrected **comment** text.",
                "created_at": "2026-11-09T10:00:00Z",
                "updated_at": "2026-11-09T10:30:00Z",
            },
            response_only=True,
            status_codes=["200"],
        ),
        OpenApiExample(
            "Blank comment",
            value={"content": ["Comment cannot be empty."]},
            response_only=True,
            status_codes=["400"],
        ),
    ],
)
@extend_schema(
    methods=["DELETE"],
    tags=["Card Comments"],
    summary="Delete your comment",
    responses={
        204: OpenApiResponse(description="Comment deleted."),
        403: OpenApiResponse(description="User cannot delete this comment."),
        404: OpenApiResponse(description="Comment not found."),
    },
)
@api_view(["PATCH", "DELETE"])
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
    if request.method == "DELETE":

        with transaction.atomic():

            ActivityService.log_card_event(
                card=comment.card,
                actor=request.user,
                action="card.comment.deleted",
                description=f"Deleted a comment from card '{comment.card.title}'.",
                field_name="comment",
                old_value=comment.content,
            )

            comment.deleted_at = timezone.now()
            comment.save(update_fields=["deleted_at"])

        return Response(status=204)
    old_content = comment.content

    serializer = CommentUpdateSerializer(
        comment,
        data=request.data,
    )
    serializer.is_valid(raise_exception=True)

    with transaction.atomic():
        comment = serializer.save()

        if old_content != comment.content:
            ActivityService.log_card_event(
                card=comment.card,
                actor=request.user,
                action="card.comment.updated",
                description=f"Edited a comment on card '{comment.card.title}'.",
                field_name="comment",
                old_value=old_content,
                new_value=comment.content,
            )

    return Response(CommentSerializer(comment).data)


@extend_schema(methods=["GET"], tags=["Card Labels"], summary="List labels on a board", description="GET /api/boards/{board_id}/card-labels/ — no request body.", responses={200: CardLabelSerializer(many=True), 403: OpenApiResponse(description="User is not a board member."), 404: OpenApiResponse(description="Board not found.")}, examples=[OpenApiExample("Labels", value=[{"id": 2, "name": "Frontend", "color": "#7C3AED"}], response_only=True, status_codes=["200"])])
@extend_schema(methods=["POST"], tags=["Card Labels"], summary="Create a label on a board", description="POST /api/boards/{board_id}/card-labels/.", request=CardLabelSerializer, responses={201: CardLabelSerializer, 400: OpenApiResponse(description="Label name or hexadecimal color is invalid, or the name is duplicated."), 403: OpenApiResponse(description="Only owner/admin can manage labels."), 404: OpenApiResponse(description="Board not found.")}, examples=[OpenApiExample("Create label", value={"name": "Frontend", "color": "#7C3AED"}, request_only=True), OpenApiExample("Label created", value={"id": 2, "name": "Frontend", "color": "#7C3AED"}, response_only=True, status_codes=["201"]), OpenApiExample("Invalid label color", value={"color": ["This value does not match the required pattern."]}, response_only=True, status_codes=["400"])])
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def board_card_labels(request, board_id):
    board, error = _board_access(request, board_id, editable=request.method == "POST")
    if error:
        return error
    if request.method == "GET":
        return Response(BoardCache.remember_board_response(
            board_id=board.pk,
            user_id=request.user.pk,
            endpoint="card-labels",
            loader=lambda: CardLabelSerializer(board.card_labels.all(), many=True).data,
        ))
    serializer = CardLabelSerializer(data=request.data, context={"board": board})
    serializer.is_valid(raise_exception=True)
    with transaction.atomic():

        label = serializer.save(board=board)

        ActivityService.log_board(
            board=board,
            actor=request.user,
            action="board.label.created",
            target_type="label",
            target_id=label.pk,
            description=f"Created label '{label.name}'.",
            field_name="label",
            new_value=label.name,
        )

    return Response(CardLabelSerializer(label).data, status=201)


@extend_schema(methods=["PATCH"], tags=["Card Labels"], summary="Update a board label", description="PATCH /api/boards/{board_id}/card-labels/{label_id}/. Send the new name, color, or both.", request=CardLabelSerializer, responses={200: CardLabelSerializer, 400: OpenApiResponse(description="Invalid or duplicated label name or invalid color."), 403: OpenApiResponse(description="Only owner/admin can manage labels."), 404: OpenApiResponse(description="Label not found." )}, examples=[OpenApiExample("Update label", value={"name": "Backend", "color": "#2563EB"}, request_only=True), OpenApiExample("Updated label", value={"id": 2, "name": "Backend", "color": "#2563EB"}, response_only=True, status_codes=["200"]), OpenApiExample("Invalid label color", value={"color": ["This value does not match the required pattern."]}, response_only=True, status_codes=["400"])])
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

        with transaction.atomic():

            ActivityService.log_board(
                board=board,
                actor=request.user,
                action="board.label.deleted",
                target_type="label",
                target_id=label.pk,
                description=f"Deleted label '{label.name}'.",
                field_name="label",
                old_value=label.name,
            )

            label.delete()

        return Response(status=204)
    old_name = label.name
    serializer = CardLabelSerializer(
        label,
        data=request.data,
        partial=True,
        context={"board": board},
    )
    serializer.is_valid(raise_exception=True)

    with transaction.atomic():

        label = serializer.save()

        if old_name != label.name:
            ActivityService.log_board(
                board=board,
                actor=request.user,
                action="board.label.updated",
                target_type="label",
                target_id=label.pk,
                description=f"Renamed label from '{old_name}' to '{label.name}'.",
                field_name="label_name",
                old_value=old_name,
                new_value=label.name,
            )

    return Response(CardLabelSerializer(label).data)


@extend_schema(
    methods=["GET"],
    tags=["Card Checklists"],
    summary="List checklists on a card",
    description="GET /api/boards/cards/{card_id}/checklists/ — returns an empty array when the card has no checklists.",
    responses={
        200: CardChecklistSerializer(many=True),
        403: OpenApiResponse(description="User is not a board member."),
        404: OpenApiResponse(description="Card not found."),
    },
    examples=[OpenApiExample(
        "Checklists",
        value=[{
            "id": 15,
            "title": "Verification",
            "items": [],
            "created_at": "2026-11-09T10:00:00Z",
        }],
        response_only=True,
        status_codes=["200"],
    ), OpenApiExample("No checklists", value=[], response_only=True, status_codes=["200"])],
)
@extend_schema(
    methods=["POST"],
    tags=["Card Checklists"],
    summary="Create a checklist on a card",
    description="POST /api/boards/cards/{card_id}/checklists/. Creates another checklist; send title only and add items through its checklist item endpoint.",
    request=CardChecklistSerializer,
    responses={
        201: CardChecklistSerializer,
        400: OpenApiResponse(description="Invalid checklist title."),
        403: OpenApiResponse(description="Only owner/admin can manage checklists."),
        404: OpenApiResponse(description="Card not found."),
    },
    examples=[
        OpenApiExample("Create checklist", value={"title": "Verification"}, request_only=True),
        OpenApiExample(
            "Checklist created",
            value={"id": 15, "title": "Verification", "items": [], "created_at": "2026-11-09T10:00:00Z"},
            response_only=True,
            status_codes=["201"],
        ),
        OpenApiExample("Invalid title", value={"title": ["This field may not be blank."]}, response_only=True, status_codes=["400"]),
    ],
)
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def card_checklist(request, card_id):
    card, _, error = _card_access(request, card_id, editable=request.method == "POST")
    if error:
        return error
    if request.method == "GET":
        return Response(BoardCache.remember_board_response(
            board_id=card.board_id,
            user_id=request.user.pk,
            endpoint="card-checklists",
            parameters={"card_id": card.pk},
            loader=lambda: CardChecklistSerializer(
                card.checklists.prefetch_related("items").all(), many=True
            ).data,
        ))
    serializer = CardChecklistSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    with transaction.atomic():

        checklist = serializer.save(
            card=card,
            created_by_user=request.user,
        )

        ActivityService.log_card_event(
            card=card,
            actor=request.user,
            action="card.checklist.created",
            description=f"Created checklist '{checklist.title}' on card '{card.title}'.",
            field_name="checklist",
            new_value=checklist.title,
        )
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

        with transaction.atomic():

            ActivityService.log_card_event(
                card=checklist.card,
                actor=request.user,
                action="card.checklist.deleted",
                description=f"Deleted checklist '{checklist.title}' from card '{checklist.card.title}'.",
                field_name="checklist",
                old_value=checklist.title,
            )

            checklist.delete()

        return Response(status=204)
    old_title = checklist.title

    serializer = CardChecklistSerializer(
        checklist,
        data=request.data,
        partial=True,
    )
    serializer.is_valid(raise_exception=True)

    with transaction.atomic():

        checklist = serializer.save()

        if old_title != checklist.title:
            ActivityService.log_card_event(
                card=checklist.card,
                actor=request.user,
                action="card.checklist.updated",
                description=f"Renamed checklist from '{old_title}' to '{checklist.title}'.",
                field_name="checklist_title",
                old_value=old_title,
                new_value=checklist.title,
            )

    return Response(CardChecklistSerializer(checklist).data)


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
        return Response(BoardCache.remember_board_response(
            board_id=checklist.card.board_id,
            user_id=request.user.pk,
            endpoint="checklist-items",
            parameters={"checklist_id": checklist.pk},
            loader=lambda: ChecklistItemSerializer(
                checklist.items.all(), many=True
            ).data,
        ))
    serializer = ChecklistItemSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    if "position" not in serializer.validated_data:
        last = checklist.items.aggregate(value=Max("position"))["value"]
        serializer.validated_data["position"] = last + 1 if last is not None else 0
    with transaction.atomic():

        item = serializer.save(
            checklist=checklist,
            created_by_user=request.user,
        )

        if item.is_completed:
            item.completed_by_user = request.user
            item.completed_at = timezone.now()
            item.save(
                update_fields=["completed_by_user", "completed_at", "updated_at"]
            )

        ActivityService.log_card_event(
            card=checklist.card,
            actor=request.user,
            action="card.checklist.item.created",
            description=f"Added checklist item '{item.content}' to '{checklist.title}'.",
            field_name="checklist_item",
            new_value=item.content,
        )

        if item.is_completed:
            ActivityService.log_card_event(
                card=checklist.card,
                actor=request.user,
                action="card.checklist.item.completed",
                description=f"Completed checklist item '{item.content}'.",
                field_name="is_completed",
                old_value=False,
                new_value=True,
            )

    return Response(
        ChecklistItemSerializer(item).data,
        status=201,
    )

@extend_schema(methods=["GET"], tags=["Card Checklists"], summary="Get a checklist item", description="GET /api/boards/checklist-items/{item_id}/ — no request body; invalid or inaccessible IDs return 404/403.", responses={200: ChecklistItemSerializer, 403: OpenApiResponse(description="User is not a board member."), 404: OpenApiResponse(description="Item not found.")}, examples=[OpenApiExample("Checklist item", value={"id": 21, "content": "Run retry tests", "story_point": 1, "is_completed": False, "position": 0, "completed_by_user": None, "completed_at": None, "created_at": "2026-11-09T10:00:00Z"}, response_only=True, status_codes=["200"])])
@extend_schema(
    methods=["PATCH"],
    tags=["Card Checklists"],
    summary="Update a checklist item",
    description=(
        "PATCH /api/boards/checklist-items/{item_id}/. Board owners/admins can "
        "edit content, story_point, and is_completed. Other board members can "
        "send only is_completed to complete or reopen the item; sending content "
        "or story_point as a regular member returns 403. Invalid values return 400."
    ),
    request=ChecklistItemSerializer,
    responses={
        200: ChecklistItemSerializer,
        400: OpenApiResponse(description="Invalid checklist item data."),
        403: OpenApiResponse(description="User cannot edit item details."),
        404: OpenApiResponse(description="Item not found."),
    },
    examples=[
        OpenApiExample(
            "Owner or admin edits item details",
            value={
                "content": "Run retry and failure recovery tests",
                "story_point": 2,
                "is_completed": False,
            },
            request_only=True,
        ),
        OpenApiExample(
            "Board member completes item",
            value={"is_completed": True},
            request_only=True,
        ),
        OpenApiExample(
            "Updated checklist item",
            value={
                "id": 21,
                "content": "Run retry and failure recovery tests",
                "story_point": 2,
                "is_completed": True,
                "position": 0,
                "completed_by_user": 3,
                "completed_at": "2026-11-09T10:30:00Z",
                "created_at": "2026-11-09T10:00:00Z",
            },
            response_only=True,
            status_codes=["200"],
        ),
        OpenApiExample(
            "Invalid story points",
            value={"story_point": ["Ensure this value is greater than or equal to 1."]},
            response_only=True,
            status_codes=["400"],
        ),
        OpenApiExample(
            "Member cannot edit item details",
            value={"detail": "Board members cannot edit board settings."},
            response_only=True,
            status_codes=["403"],
        ),
    ],
)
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
        return Response(BoardCache.remember_board_response(
            board_id=card.board_id,
            user_id=request.user.pk,
            endpoint="checklist-item-detail",
            parameters={"item_id": item.pk},
            loader=lambda: ChecklistItemSerializer(item).data,
        ))
    if request.method == "DELETE":

        with transaction.atomic():

            ActivityService.log_card_event(
                card=item.checklist.card,
                actor=request.user,
                action="card.checklist.item.deleted",
                description=f"Deleted checklist item '{item.content}'.",
                field_name="checklist_item",
                old_value=item.content,
            )

            item.delete()

        return Response(status=204)
    old_values = {
        "content": item.content,
        "story_point": item.story_point,
        "is_completed": item.is_completed,
        "position": item.position,
    }
    serializer = ChecklistItemSerializer(
        item,
        data=request.data,
        partial=True,
    )
    serializer.is_valid(raise_exception=True)

    with transaction.atomic():

        item = serializer.save()

        if item.is_completed and not old_values["is_completed"]:
            item.completed_by_user = request.user
            item.completed_at = timezone.now()

        elif not item.is_completed:
            item.completed_by_user = None
            item.completed_at = None

        item.save(
            update_fields=[
                "completed_by_user",
                "completed_at",
                "updated_at",
            ]
        )

        new_values = {
            "content": item.content,
            "story_point": item.story_point,
            "is_completed": item.is_completed,
            "position": item.position,
        }

        for field, old_value in old_values.items():

            new_value = new_values[field]

            if old_value == new_value:
                continue

            if field == "is_completed":
                action = (
                    "card.checklist.item.completed"
                    if new_value
                    else "card.checklist.item.reopened"
                )

                description = (
                    f"{'Completed' if new_value else 'Reopened'} "
                    f"checklist item '{item.content}'."
                )

            else:
                action = f"card.checklist.item.updated.{field}"

                description = (
                    f"Updated {field} of checklist item "
                    f"'{item.content}'."
                )

            ActivityService.log_card_event(
                card=item.checklist.card,
                actor=request.user,
                action=action,
                description=description,
                field_name=field,
                old_value=old_value,
                new_value=new_value,
            )

    return Response(ChecklistItemSerializer(item).data)

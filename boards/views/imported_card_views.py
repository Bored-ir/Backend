from django.db import transaction
from django.db.models import Max
from django.http import HttpResponse
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
)
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    parser_classes,
    permission_classes,
)
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from boards.models import Board, BoardMember, ImportedCard
from boards.serializers.imported_card_serializers import (
    CsvImportUploadSerializer,
    ImportedCardSerializer,
    TransferImportedCardsSerializer,
)
from boards.services.board_service import BoardService
from boards.services.csv_import_service import (
    MAX_FILE_SIZE,
    CsvImportError,
    build_template_csv,
    parse_import_csv,
    transfer_imported_cards as transfer_imported_cards_service,
)


ALLOWED_CSV_CONTENT_TYPES = {
    "text/csv",
    "application/csv",
    "text/x-csv",
    "application/x-csv",
    "application/vnd.ms-excel",
}


def _import_dedup_key(title, description, label_names):
    return (
        (title or "").strip().casefold(),
        (description or "").strip().casefold(),
        tuple(
            sorted(
                label.strip().casefold()
                for label in (label_names or [])
                if label and label.strip()
            )
        ),
    )


def _editable_board_or_error(request, board_id):
    try:
        board = BoardService.get_editable_board(request.user, board_id)
    except Board.DoesNotExist:
        return None, Response(
            {"detail": "Board not found."}, status=status.HTTP_404_NOT_FOUND
        )
    except PermissionDenied as exc:
        return None, Response(
            {"detail": str(exc.detail)}, status=status.HTTP_403_FORBIDDEN
        )
    return board, None


@extend_schema(
    tags=["CSV to Card"],
    summary="Get the current user's role on a board",
    description=(
        "Returns the authenticated user's role on a board so the client can "
        "decide whether to show owner/admin-only features such as CSV import. "
        "Roles are owner, admin, member, or viewer (public board non-member)."
    ),
    responses={
        200: OpenApiResponse(description="{board_id, role, can_manage}"),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="User cannot access this board."),
        404: OpenApiResponse(description="Board not found."),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def board_my_role(request, board_id):
    try:
        board = BoardService.get_accessible_board(request.user, board_id)
    except Board.DoesNotExist:
        return Response(
            {"detail": "Board not found."}, status=status.HTTP_404_NOT_FOUND
        )
    except PermissionDenied:
        return Response(
            {"detail": "You do not have access to this board."},
            status=status.HTTP_403_FORBIDDEN,
        )

    if board.owner_id == request.user.pk:
        role, can_manage = "owner", True
    else:
        membership = BoardMember.objects.filter(
            board=board, user=request.user
        ).first()
        if membership is None:
            role, can_manage = "viewer", False
        elif membership.role == BoardMember.Role.ADMIN:
            role, can_manage = "admin", True
        else:
            role, can_manage = "member", False

    return Response(
        {"board_id": board.pk, "role": role, "can_manage": can_manage}
    )


@extend_schema(
    tags=["CSV to Card"],
    summary="Download the CSV-to-card template",
    description=(
        "Streams the fixed CSV template used to import cards. Use the 'lang' "
        "query parameter to choose the template language: 'en' (default) or "
        "'fa'. The Persian template uses Persian column headers (عنوان, "
        "توضیحات, اولویت, امتیاز, برچسب, چک لیست) and Persian sample rows. "
        "English columns: Title (required), Description, Priority "
        "(high/medium/low or زیاد/متوسط/کم), Story Points, Labels (separated "
        "by ';'), and Checklist (items separated by '|')."
    ),
    parameters=[
        OpenApiParameter(
            name="lang",
            type=str,
            location=OpenApiParameter.QUERY,
            required=False,
            enum=["en", "fa"],
            description="Template language: 'en' (default) or 'fa'.",
        )
    ],
    responses={
        200: OpenApiResponse(description="A downloadable CSV file."),
        401: OpenApiResponse(description="Authentication required."),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def import_template_csv(request):
    lang = (request.query_params.get("lang") or "en").strip().lower()
    if lang not in ("en", "fa"):
        lang = "en"
    content = "\ufeff\ufeff" + build_template_csv(lang)
    response = HttpResponse(content, content_type="text/csv; charset=utf-8")
    filename = (
        "card-import-template-fa.csv"
        if lang == "fa"
        else "card-import-template.csv"
    )
    response["Content-Disposition"] = (
        f'attachment; filename="{filename}"'
    )
    return response


@extend_schema(
    tags=["CSV to Card"],
    summary="List staged (imported) cards for a board",
    description=(
        "Returns all cards extracted from uploaded CSV files that have not yet "
        "been transferred into a board list. Only the board owner or an admin "
        "may access this endpoint."
    ),
    responses={
        200: ImportedCardSerializer(many=True),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="Only the board owner or an admin can access this."),
        404: OpenApiResponse(description="Board not found."),
    },
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def imported_cards(request, board_id):
    board, error = _editable_board_or_error(request, board_id)
    if error:
        return error

    cards = (
        ImportedCard.objects.filter(board=board)
        .prefetch_related("assignees")
        .order_by("position", "id")
    )
    return Response(ImportedCardSerializer(cards, many=True).data)


@extend_schema(
    tags=["CSV to Card"],
    summary="Upload a CSV file and extract cards",
    description=(
        "Uploads a CSV file (multipart field 'file') and creates staged cards "
        "for every valid row. Invalid rows are skipped and reported in "
        "'errors' with their line number. Rows that match an already staged "
        "card on the board by title, description, and labels "
        "(case-insensitive) are skipped and reported in 'skipped'. Valid "
        "rows are appended to any previously imported staged cards. Only the "
        "board owner or an admin may import. Only genuine .csv files are "
        "accepted (validated by extension, Content-Type, and content); the "
        "maximum file size is 50 MB. Column headers may be English or "
        "Persian (e.g. Title/عنوان, Priority/اولویت); they are detected "
        "automatically, so no language parameter is required."
    ),
    request=CsvImportUploadSerializer,
    responses={
        200: OpenApiResponse(
            description=(
                "{imported_count, error_count, skipped_count, skipped, "
                "errors, imported_cards}"
            )
        ),
        400: OpenApiResponse(description="Missing/invalid file or unreadable CSV."),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="Only the board owner or an admin can import."),
        404: OpenApiResponse(description="Board not found."),
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def import_cards_csv(request, board_id):
    board, error = _editable_board_or_error(request, board_id)
    if error:
        return error

    uploaded = request.FILES.get("file")
    if uploaded is None:
        return Response(
            {"file": ["No file was uploaded."]},
            status=status.HTTP_400_BAD_REQUEST,
        )

    filename = (uploaded.name or "").strip()
    if not filename.lower().endswith(".csv"):
        return Response(
            {"file": ["Only .csv files are allowed."]},
            status=status.HTTP_400_BAD_REQUEST,
        )

    content_type = (uploaded.content_type or "").split(";")[0].strip().lower()
    if content_type not in ALLOWED_CSV_CONTENT_TYPES:
        return Response(
            {"file": ["Only CSV files are allowed."]},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if uploaded.size <= 0:
        return Response(
            {"file": ["The uploaded file is empty."]},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if uploaded.size > MAX_FILE_SIZE:
        return Response(
            {
                "file": [
                    f"File size must not exceed "
                    f"{MAX_FILE_SIZE // (1024 * 1024)} MB."
                ]
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        valid_rows, errors = parse_import_csv(uploaded)
    except CsvImportError as exc:
        return Response(
            {"file": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST
        )

    created_cards = []
    skipped = []
    if valid_rows:
        with transaction.atomic():
            seen_keys = {
                _import_dedup_key(title, description, label_names)
                for title, description, label_names in ImportedCard.objects.filter(
                    board=board
                ).values_list("title", "description", "label_names")
            }
            max_position = ImportedCard.objects.filter(board=board).aggregate(
                value=Max("position")
            )["value"]
            start_position = (
                max_position + 1 if max_position is not None else 0
            )
            for row in valid_rows:
                key = _import_dedup_key(
                    row["title"], row["description"], row["label_names"]
                )
                if key in seen_keys:
                    skipped.append(
                        {
                            "line": row["line"],
                            "title": row["title"],
                            "reason": (
                                "A staged card with the same title, "
                                "description, and labels already exists on "
                                "the board."
                            ),
                        }
                    )
                    continue
                seen_keys.add(key)
                created_cards.append(
                    ImportedCard.objects.create(
                        board=board,
                        created_by=request.user,
                        title=row["title"],
                        description=row["description"],
                        priority=row["priority"],
                        story_point=row["story_point"],
                        label_names=row["label_names"],
                        checklist_items=row["checklist_items"],
                        position=start_position + len(created_cards),
                    )
                )

    return Response(
        {
            "imported_count": len(created_cards),
            "error_count": len(errors),
            "skipped_count": len(skipped),
            "skipped": skipped,
            "errors": errors,
            "imported_cards": ImportedCardSerializer(
                created_cards, many=True
            ).data,
        }
    )


@extend_schema(
    tags=["CSV to Card"],
    summary="Get, edit, or delete a staged card",
    description=(
        "Retrieves, partially updates, or deletes a single staged card. "
        "Editable fields mirror a card: title, description, priority, "
        "story_point, due_date, label_ids/label_names, checklist_items, and "
        "assignee_ids. Use GET /api/boards/{board_id}/card-labels/ to list the "
        "board's labels for the picker (same pattern as board members for "
        "assignees). The response also returns a resolved 'labels' list. "
        "Only the board owner or an admin may access this endpoint."
    ),
    request=ImportedCardSerializer,
    responses={
        200: ImportedCardSerializer,
        204: OpenApiResponse(description="Staged card deleted."),
        400: OpenApiResponse(description="Invalid staged card data."),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="Only the board owner or an admin can access this."),
        404: OpenApiResponse(description="Staged card not found."),
    },
)
@api_view(["GET", "PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def imported_card_detail(request, imported_card_id):
    imported = ImportedCard.objects.filter(pk=imported_card_id).first()
    if imported is None:
        return Response(
            {"detail": "Imported card not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    board, error = _editable_board_or_error(request, imported.board_id)
    if error:
        return error

    if request.method == "GET":
        return Response(ImportedCardSerializer(imported).data)

    if request.method == "DELETE":
        imported.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    serializer = ImportedCardSerializer(
        imported,
        data=request.data,
        partial=True,
        context={"board": board},
    )
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return Response(ImportedCardSerializer(imported).data)


@extend_schema(
    tags=["CSV to Card"],
    summary="Transfer staged cards into a board list",
    description=(
        "Creates real cards in the selected board list from the chosen staged "
        "cards, then removes those staged cards. Missing labels are created on "
        "the board during transfer. Unselected staged cards remain. Only the "
        "board owner or an admin may transfer."
    ),
    request=TransferImportedCardsSerializer,
    responses={
        200: OpenApiResponse(description="{transferred_count, cards}"),
        400: OpenApiResponse(description="Invalid list or staged card IDs."),
        401: OpenApiResponse(description="Authentication required."),
        403: OpenApiResponse(description="Only the board owner or an admin can transfer."),
        404: OpenApiResponse(description="Board not found."),
    },
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def transfer_imported_cards(request, board_id):
    board, error = _editable_board_or_error(request, board_id)
    if error:
        return error

    serializer = TransferImportedCardsSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    created_cards = transfer_imported_cards_service(
        board=board,
        board_list_id=serializer.validated_data["board_list_id"],
        imported_card_ids=serializer.validated_data["imported_card_ids"],
        user=request.user,
    )

    from boards.serializers.card_serializers import CardSerializer

    return Response(
        {
            "transferred_count": len(created_cards),
            "cards": CardSerializer(
                created_cards, many=True, context={"board": board}
            ).data,
        }
    )

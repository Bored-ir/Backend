"""CSV template, parsing, and transfer helpers for the CSV-to-card feature."""

import csv
import io
from datetime import datetime, time

from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework.exceptions import ValidationError as DRFValidationError

from boards.models import (
    Board,
    BoardList,
    Card,
    CardChecklist,
    CardLabel,
    ChecklistItem,
    ImportedCard,
)
from boards.services.activity_service import ActivityService


TEMPLATE_COLUMNS = [
    "Title",
    "Description",
    "Priority",
    "Story Points",
    "Due Date",
    "Labels",
    "Checklist",
]

MAX_FILE_SIZE = 50 * 1024 * 1024
MAX_ROWS = 1000
LABEL_SEPARATOR = ";"
CHECKLIST_SEPARATOR = "|"

# Byte signatures of common non-CSV file formats. A CSV file is plain UTF-8
# text, so a file starting with one of these is rejected even if it was
# renamed to ".csv".
BINARY_SIGNATURES = (
    b"PK\x03\x04",  # ZIP / DOCX / XLSX
    b"PK\x05\x06",
    b"PK\x07\x08",
    b"%PDF",
    b"\x89PNG\r\n\x1a\n",
    b"GIF87a",
    b"GIF89a",
    b"\xff\xd8\xff",  # JPEG
    b"\x7fELF",
    b"MZ",  # Windows PE
    b"\xd0\xcf\x11\xe0",  # legacy Office (XLS/DOC)
)


class CsvImportError(Exception):
    """Raised when the uploaded CSV file cannot be parsed as a whole."""


def build_template_csv():
    """Return the fixed, downloadable CSV template as text."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(TEMPLATE_COLUMNS)
    writer.writerow(
        [
            "Fix login bug",
            "Investigate login retries",
            "high",
            "5",
            "2026-12-15T09:00:00Z",
            "Backend;Bug",
            "Reproduce issue|Write fix|Add tests",
        ]
    )
    writer.writerow(
        [
            "Update dashboard",
            "",
            "medium",
            "3",
            "",
            "Frontend",
            "",
        ]
    )
    return buffer.getvalue()


def _parse_due_date(value):
    """Parse an ISO 8601 date or datetime into an aware datetime."""
    parsed_datetime = parse_datetime(value)
    if parsed_datetime is not None:
        if timezone.is_naive(parsed_datetime):
            return timezone.make_aware(
                parsed_datetime, timezone.get_current_timezone()
            )
        return parsed_datetime

    parsed_date = parse_date(value)
    if parsed_date is not None:
        naive = datetime.combine(parsed_date, time.min)
        return timezone.make_aware(naive, timezone.get_current_timezone())

    raise ValueError("Invalid date")


def _split_values(raw, separator, *, dedupe):
    seen = set()
    result = []
    for part in raw.split(separator):
        cleaned = part.strip()
        if not cleaned:
            continue
        if dedupe:
            key = cleaned.lower()
            if key in seen:
                continue
            seen.add(key)
        result.append(cleaned)
    return result


def parse_import_csv(uploaded_file):
    """Parse an uploaded CSV file into validated rows and per-row errors.

    Returns ``(valid_rows, errors)`` where each valid row is a dict ready to
    create an ``ImportedCard`` and each error is
    ``{"line": int, "field": str, "message": str}``.
    """
    raw = uploaded_file.read()
    if b"\x00" in raw or raw.startswith(BINARY_SIGNATURES):
        raise CsvImportError("The uploaded file is not a valid CSV file.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise CsvImportError("The CSV file must be UTF-8 encoded.")

    reader = csv.reader(io.StringIO(text))
    try:
        header_row = next(reader)
    except StopIteration:
        raise CsvImportError("The CSV file is empty.")

    header_map = {}
    for index, name in enumerate(header_row):
        key = name.strip().lower()
        if key and key not in header_map:
            header_map[key] = index

    if "title" not in header_map:
        raise CsvImportError("The CSV file must contain a 'Title' column.")

    valid_rows = []
    errors = []
    processed_rows = 0

    for row in reader:
        if not any(cell.strip() for cell in row):
            continue

        processed_rows += 1
        if processed_rows > MAX_ROWS:
            raise CsvImportError(
                f"The CSV file may contain at most {MAX_ROWS} rows."
            )

        line_number = reader.line_num

        def get(column):
            index = header_map.get(column)
            if index is None or index >= len(row):
                return ""
            return row[index]

        row_errors = []

        title = get("title").strip()
        if not title:
            row_errors.append(
                {"line": line_number, "field": "title", "message": "Title is required."}
            )
        elif len(title) > 255:
            row_errors.append(
                {
                    "line": line_number,
                    "field": "title",
                    "message": "Title must be at most 255 characters.",
                }
            )

        description = get("description").strip()

        priority_raw = get("priority").strip().lower()
        if not priority_raw:
            priority = Card.Priority.MEDIUM
        elif priority_raw in {
            Card.Priority.HIGH,
            Card.Priority.MEDIUM,
            Card.Priority.LOW,
        }:
            priority = priority_raw
        else:
            priority = None
            row_errors.append(
                {
                    "line": line_number,
                    "field": "priority",
                    "message": "Priority must be one of: high, medium, low.",
                }
            )

        story_points_raw = get("story points").strip()
        if not story_points_raw:
            story_point = None
        else:
            try:
                story_point = int(story_points_raw)
                if story_point < 1:
                    raise ValueError
            except ValueError:
                story_point = None
                row_errors.append(
                    {
                        "line": line_number,
                        "field": "story points",
                        "message": "Story Points must be a positive integer.",
                    }
                )

        due_date_raw = get("due date").strip()
        if not due_date_raw:
            due_date = None
        else:
            try:
                due_date = _parse_due_date(due_date_raw)
            except ValueError:
                due_date = None
                row_errors.append(
                    {
                        "line": line_number,
                        "field": "due date",
                        "message": "Due Date must be an ISO 8601 date or datetime.",
                    }
                )

        label_names = _split_values(
            get("labels"), LABEL_SEPARATOR, dedupe=True
        )
        checklist_items = _split_values(
            get("checklist"), CHECKLIST_SEPARATOR, dedupe=False
        )

        if row_errors:
            errors.extend(row_errors)
            continue

        valid_rows.append(
            {
                "title": title,
                "description": description,
                "priority": priority,
                "story_point": story_point,
                "due_date": due_date,
                "label_names": label_names,
                "checklist_items": checklist_items,
            }
        )

    return valid_rows, errors


def _resolve_or_create_labels(board, names):
    """Match label names to board labels, creating the missing ones."""
    labels = []
    for name in names:
        label = CardLabel.objects.filter(board=board, name__iexact=name).first()
        if label is None:
            label = CardLabel.objects.create(board=board, name=name)
        labels.append(label)
    return labels


def transfer_imported_cards(board, board_list_id, imported_card_ids, user):
    """Create real cards in ``board_list_id`` from the selected staging rows.

    All selected staging rows are moved atomically; any validation failure
    rolls the whole transfer back. Returns the created ``Card`` instances.
    """
    board_list = BoardList.objects.filter(pk=board_list_id, board=board).first()
    if board_list is None:
        raise DRFValidationError(
            {"board_list_id": ["Choose a list from this board."]}
        )

    unique_ids = set(imported_card_ids)

    with transaction.atomic():
        locked_board = Board.objects.select_for_update().get(pk=board.pk)
        board_list = (
            BoardList.objects.select_for_update()
            .filter(pk=board_list.pk, board=locked_board)
            .first()
        )
        if board_list is None:
            raise DRFValidationError(
                {"board_list_id": ["Choose a list from this board."]}
            )

        imported_cards = list(
            ImportedCard.objects.select_for_update()
            .filter(pk__in=unique_ids, board=locked_board)
            .prefetch_related("assignees")
            .order_by("position", "id")
        )
        if len(imported_cards) != len(unique_ids):
            raise DRFValidationError(
                {
                    "imported_card_ids": [
                        "Some imported cards were not found on this board."
                    ]
                }
            )

        max_position = Card.objects.filter(board_list=board_list).aggregate(
            value=Max("position")
        )["value"]
        start_position = max_position + 1 if max_position is not None else 0
        max_number = (
            Card.objects.filter(board=locked_board).aggregate(
                value=Max("card_number")
            )["value"]
            or 0
        )

        created_cards = []
        for offset, imported in enumerate(imported_cards):
            card = Card.objects.create(
                board=locked_board,
                board_list=board_list,
                card_number=max_number + offset + 1,
                title=imported.title,
                description=imported.description,
                priority=imported.priority,
                story_point=imported.story_point,
                due_date=imported.due_date,
                created_by_user=user,
                sprint_number=locked_board.current_sprint_number,
                position=start_position + offset,
            )

            labels = _resolve_or_create_labels(locked_board, imported.label_names)
            if labels:
                card.labels.set(labels)

            assignees = list(imported.assignees.all())
            if assignees:
                card.assignees.set(assignees)

            if imported.checklist_items:
                checklist = CardChecklist.objects.create(
                    card=card,
                    title="Checklist",
                    created_by_user=user,
                )
                ChecklistItem.objects.bulk_create(
                    [
                        ChecklistItem(
                            checklist=checklist,
                            content=content,
                            position=index,
                            created_by_user=user,
                        )
                        for index, content in enumerate(imported.checklist_items)
                    ]
                )

            ActivityService.log_card_event(
                card=card,
                actor=user,
                action="card.created",
                description=f"Created card '{card.title}' from CSV import.",
                new_value=card.title,
            )
            created_cards.append(card)

        locked_board.next_card_number = max_number + len(imported_cards) + 1
        locked_board.save(update_fields=["next_card_number"])

        ImportedCard.objects.filter(
            pk__in=[card.pk for card in imported_cards]
        ).delete()

    return created_cards

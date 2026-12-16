"""Build a portable JSON snapshot of a board, grouped by sprint and list."""

from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import Prefetch

from boards.models import BoardList, Card, CardActivity, ChecklistItem, Comment
from boards.services.activity_service import activity_description


def _user_data(user):
    if user is None:
        return None
    return {
        "id": user.pk,
        "display_name": user.display_name,
    }


def _card_data(card):
    checklists = card.checklists.all()

    return {
        "id": card.pk,
        "card_number": card.card_number,
        "title": card.title,
        "description": card.description,
        "priority": card.priority,
        "sprint_number": card.sprint_number,
        "story_point": card.story_point,
        "position": card.position,
        "due_date": card.due_date,
        "created_at": card.created_at,
        "updated_at": card.updated_at,
        "is_completed": card.is_completed,
        "completed_at": card.completed_at,
        "is_archived": card.is_archived,
        "created_by": _user_data(card.created_by_user),
        "done_label": (
            {"id": card.label_of_done_id, "name": card.label_of_done.name}
            if card.label_of_done_id else None
        ),
        "assignees": [_user_data(user) for user in card.assignees.all()],
        "labels": [
            {"id": label.pk, "name": label.name, "color": label.color}
            for label in card.labels.all()
        ],
        "attachments": [
            {
                "id": attachment.pk,
                "original_name": attachment.original_name,
                "content_type": attachment.content_type,
                "file_size": attachment.file_size,
                "uploaded_at": attachment.uploaded_at,
                "uploaded_by": _user_data(attachment.uploaded_by),
            }
            for attachment in card.attachments.all()
        ],
        "checklists": [
            {
                "id": checklist.pk,
                "title": checklist.title,
                "items": [
                    {
                        "id": item.pk,
                        "content": item.content,
                        "story_point": item.story_point,
                        "is_completed": item.is_completed,
                        "position": item.position,
                        "completed_at": item.completed_at,
                    }
                    for item in checklist.items.all()
                ],
            }
            for checklist in checklists
        ],
        "comments": [
            {
                "id": comment.pk,
                "content": comment.content,
                "created_at": comment.created_at,
                "updated_at": comment.updated_at,
                "user": _user_data(comment.user),
            }
            for comment in card.export_comments
        ],
        "activities": [
            {
                "id": activity.pk,
                "action": activity.action,
                "field_name": activity.field_name,
                "old_value": activity.details.get("old_value"),
                "new_value": activity.details.get("new_value"),
                "description": activity_description(activity.action, details=activity.details),
                "created_at": activity.created_at,
                "actor": _user_data(activity.actor),
            }
            for activity in card.export_activities
        ],
    }


def build_board_export(board, start_sprint, end_sprint, include_activities=True):
    cards = (
        Card.objects.filter(board_id=board.pk)
        .select_related("created_by_user", "label_of_done", "board_list")
        .prefetch_related(
            "assignees",
            "labels",
            "attachments__uploaded_by",
            Prefetch(
                "activities",
                queryset=CardActivity.objects
                .select_related("actor")
                .order_by("created_at", "id"),
                to_attr="export_activities",
            ),
            Prefetch(
                "comments",
                queryset=Comment.objects
                .filter(deleted_at__isnull=True)
                .select_related("user"),
                to_attr="export_comments",
            ),
            Prefetch(
                "checklists__items",
                queryset=ChecklistItem.objects.order_by("position", "id"),
            ),
        )
        .order_by("position", "id")
    )
    cards_by_sprint_and_list = {}
    unassigned_by_list = {}
    for card in cards:
        if not include_activities:
            card.export_activities = []
        if card.sprint_number is None:
            unassigned_by_list.setdefault(card.board_list_id, []).append(_card_data(card))
        elif start_sprint <= card.sprint_number <= end_sprint:
            cards_by_sprint_and_list.setdefault(
                (card.sprint_number, card.board_list_id), []
            ).append(_card_data(card))

    lists = list(
        BoardList.objects.filter(board_id=board.pk).order_by("position", "id")
    )

    def list_data(board_list, sprint_number=None, *, unassigned=False):
        source = unassigned_by_list if unassigned else cards_by_sprint_and_list
        key = board_list.pk if unassigned else (sprint_number, board_list.pk)
        return {
            "id": board_list.pk,
            "name": board_list.name,
            "description": board_list.description,
            "position": board_list.position,
            "color": board_list.color,
            "is_archived": board_list.is_archived,
            "cards": source.get(key, []),
        }

    return {
        "format_version": 1,
        "board": {
            "id": board.pk,
            "name": board.name,
            "description": board.description,
            "category": board.category,
            "current_sprint_number": board.current_sprint_number,
            "sprint_duration_days": board.sprint_duration_days,
            "sprint_started_at": board.sprint_started_at,
            "created_at": board.created_at,
            "updated_at": board.updated_at,
            "is_archived": board.is_archived,
        },
        "sprint_range": {"start": start_sprint, "end": end_sprint},
        "sprints": [
            {
                "number": sprint_number,
                "lists": [list_data(board_list, sprint_number) for board_list in lists],
            }
            for sprint_number in range(start_sprint, end_sprint + 1)
        ],
        "unassigned_cards": [list_data(board_list, unassigned=True) for board_list in lists],
    }


def encode_board_export(data):
    import json

    return json.dumps(data, cls=DjangoJSONEncoder, ensure_ascii=False, indent=2)

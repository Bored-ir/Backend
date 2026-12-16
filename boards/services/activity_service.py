from boards.models import BoardActivity, CardActivity
from django.db import transaction


DESCRIPTIONS = {
    "board.created": "Created the board.",
    "board.member_role_changed": "Changed a member's role.",
    "board.member_removed": "Removed a member from the board.",
    "board.member_left": "Left the board.",
    "board.member_joined": "Joined the board.",
    "board.label.created": "Created a label.",
    "board.label.updated": "Updated a label.",
    "board.label.deleted": "Deleted a label.",
    "list.created": "Created a list.",
    "list.updated.name": "Renamed a list.",
    "list.deleted": "Deleted a list.",
    "card.created": "Created a card.",
    "card.deleted": "Deleted a card.",
    "card.moved": "Moved a card to another list.",
    "card.comment.created": "Added a comment.",
    "card.comment.updated": "Edited a comment.",
    "card.comment.deleted": "Deleted a comment.",
    "card.attachment.uploaded": "Added an attachment.",
    "card.attachment.deleted": "Deleted an attachment.",
    "card.checklist.created": "Created a checklist.",
    "card.checklist.updated": "Renamed a checklist.",
    "card.checklist.deleted": "Deleted a checklist.",
    "card.checklist.item.created": "Added a checklist item.",
    "card.checklist.item.deleted": "Deleted a checklist item.",
    "card.checklist.item.completed": "Completed a checklist item.",
    "card.checklist.item.reopened": "Reopened a checklist item.",
}

FIELD_LABELS = {
    "name": "name", "title": "title", "description": "description",
    "priority": "priority", "assignee": "assignees", "sprint_number": "sprint",
    "story_point": "story points", "due_date": "due date", "labels": "labels",
    "is_archived": "archive status", "is_public": "visibility",
    "is_completed": "completion status", "category": "category",
    "icon_id": "icon", "cover_image_id": "cover image",
    "sprint_duration_days": "sprint duration", "sprint_started_at": "sprint start date",
    "current_sprint_number": "current sprint", "content": "content", "position": "position",
}

VALUE_ACTIONS = {
    "board.updated.name", "board.updated.category", "board.updated.sprint_duration_days",
    "board.updated.sprint_started_at", "board.updated.current_sprint_number",
    "board.updated.is_public", "board.updated.is_archived", "board.member_role_changed",
    "list.created", "list.updated.name", "list.deleted",
    "board.label.created", "board.label.updated", "board.label.deleted",
    "card.updated.title", "card.updated.priority", "card.updated.sprint_number",
    "card.updated.story_point", "card.updated.due_date", "card.updated.is_completed",
    "card.updated.is_archived", "card.updated.assignee", "card.updated.labels", "card.moved",
    "card.checklist.item.updated.content",
}


def activity_details(action, old_value, new_value, card_title=None):
    details = {}
    if card_title is not None:
        details["card_title"] = card_title
    if action in VALUE_ACTIONS:
        details.update(old_value=old_value, new_value=new_value)
    return details


def display_value(value):
    if value is None or value == "":
        return "not set"
    return str(value)


def activity_description(action, *, details=None, member_name=None):
    details = details or {}
    card_title = details.get("card_title")
    card = f"card '{card_title}'" if card_title is not None else "the card"
    has_values = "old_value" in details and "new_value" in details
    old = display_value(details.get("old_value"))
    new = display_value(details.get("new_value"))

    if has_values:
        if action in {"board.updated.is_public", "board.updated.is_archived"}:
            if action.endswith("is_public"):
                return "Made the board public." if details["new_value"] else "Made the board private."
            return "Archived the board." if details["new_value"] else "Restored the board from the archive."
        if action in {"card.updated.is_completed", "card.updated.is_archived"}:
            if action.endswith("is_completed"):
                return f"{'Completed' if details['new_value'] else 'Reopened'} {card}."
            return f"{'Archived' if details['new_value'] else 'Restored'} {card}."
        if action in {"list.created", "board.label.created"}:
            return f"Created {'list' if action.startswith('list.') else 'label'} '{new}'."
        if action in {"list.deleted", "board.label.deleted"}:
            return f"Deleted {'list' if action.startswith('list.') else 'label'} '{old}'."
        if action in {"list.updated.name", "board.label.updated"}:
            return f"Renamed {'list' if action.startswith('list.') else 'label'} from '{old}' to '{new}'."
        if action == "card.moved":
            return f"Moved {card} from list '{old}' to '{new}'."
        if action in {"card.updated.assignee", "card.updated.labels"}:
            old_items = details.get("old_value") or []
            new_items = details.get("new_value") or []
            added = details.get("added", [str(item) for item in new_items if item not in old_items])
            removed = details.get("removed", [str(item) for item in old_items if item not in new_items])
            subject = "assignees" if action.endswith("assignee") else "labels"
            changes = []
            if added:
                changes.append(f"added {', '.join(added)}")
            if removed:
                changes.append(f"removed {', '.join(removed)}")
            if changes:
                return f"Updated {subject} of {card}: {'; '.join(changes)}."
        if action == "card.updated.title":
            return f"Changed card title from '{old}' to '{new}'."
        if action == "card.checklist.item.updated.content":
            return f"Changed a checklist item on {card} from '{old}' to '{new}'."
        if action == "board.member_role_changed" and member_name:
            return f"Changed {member_name}'s role from '{old}' to '{new}'."
        for prefix, subject in (("board.updated.", "the board"), ("card.updated.", card)):
            if action.startswith(prefix):
                label = FIELD_LABELS.get(action[len(prefix):])
                if label:
                    return f"Changed the {label} of {subject} from '{old}' to '{new}'."

    if action in DESCRIPTIONS:
        description = DESCRIPTIONS[action]
    else:
        description = "Updated the board."
        for prefix, subject in (("board.updated.", "board"), ("card.updated.", "card"),
                                ("card.checklist.item.updated.", "checklist item")):
            if action.startswith(prefix):
                label = FIELD_LABELS.get(action[len(prefix):])
                description = f"Updated the {subject}'s {label}." if label else f"Updated the {subject}."
                break

    if member_name and action == "board.member_removed":
        return f"Removed {member_name} from the board."
    if member_name and action == "board.member_role_changed":
        return f"Changed {member_name}'s role."
    if card_title is not None and action.startswith("card."):
        card_label = f"card '{card_title}'"
        if description.startswith("Updated the card's "):
            field = description.removeprefix("Updated the card's ").rstrip(".")
            return f"Updated the {field} of {card_label}."
        if "a card" in description:
            return description.replace("a card", card_label)
        if "the card" in description:
            return description.replace("the card", card_label)
        return f"{description.rstrip('.')} on {card_label}."
    return description


class ActivityService:

    @staticmethod
    def log_board(
        board,
        actor,
        action,
        description,
        field_name="",
        old_value="",
        new_value="",
        target_type="",
        target_id=None,
        details=None,
    ):
        """
        Create an activity visible in the board activity feed.
        """

        details = details if details is not None else activity_details(action, old_value, new_value)
        return BoardActivity.objects.create(
            board=board,
            actor=actor,
            action=action,
            description=activity_description(action, details=details),
            field_name=field_name,
            old_value="",
            new_value="",
            board_identifier=board.pk,
            target_type=target_type,
            target_id=target_id,
            details=details,
        )

    @staticmethod
    def log_card(
        card,
        actor,
        action,
        description,
        field_name="",
        old_value="",
        new_value="",
        details=None,
    ):
        """
        Create an activity related to a specific card.
        """

        details = details if details is not None else activity_details(action, old_value, new_value)
        return CardActivity.objects.create(
            card=card,
            actor=actor,
            action=action,
            description=activity_description(action, details=details),
            field_name=field_name,
            old_value="",
            new_value="",
            card_identifier=card.pk,
            details=details,
        )

    @staticmethod
    @transaction.atomic
    def log_card_event(
        card,
        actor,
        action,
        description,
        field_name="",
        old_value="",
        new_value="",
        changes=None,
    ):
        """
        Save the activity both in the board feed and card history.
        """

        details = activity_details(action, old_value, new_value, card.title)
        if changes is not None:
            details.update(changes)
        ActivityService.log_board(
            board=card.board,
            actor=actor,
            action=action,
            description=description,
            field_name=field_name,
            old_value=old_value,
            new_value=new_value,
            target_type="card",
            target_id=card.pk,
            details=details,
        )

        ActivityService.log_card(
            card=card,
            actor=actor,
            action=action,
            description=description,
            field_name=field_name,
            old_value=old_value,
            new_value=new_value,
            details=details,
        )

    @staticmethod
    def log_card_update(card, actor, old_values, new_values, list_names=None, assignee_names=None):
        """
        Compare card values and log only actual changes.
        """

        for field, old_value in old_values.items():
            new_value = new_values.get(field)
            changes = None

            if field == "position":
                continue

            if old_value == new_value:
                continue

            if field == "board_list":
                action = "card.moved"
                if list_names is not None:
                    old_value = list_names.get(old_value, "Unknown list")
                    new_value = list_names.get(new_value, "Unknown list")
            else:
                action = f"card.updated.{field}"
                if field == "assignee" and assignee_names is not None:
                    changes = {
                        "added": [assignee_names.get(user_id, "Unknown member") for user_id in new_value if user_id not in old_value],
                        "removed": [assignee_names.get(user_id, "Unknown member") for user_id in old_value if user_id not in new_value],
                    }
                    old_value = [assignee_names.get(user_id, "Unknown member") for user_id in old_value]
                    new_value = [assignee_names.get(user_id, "Unknown member") for user_id in new_value]

            ActivityService.log_card_event(
                card=card,
                actor=actor,
                action=action,
                description=activity_description(action),
                field_name=field,
                old_value=old_value,
                new_value=new_value,
                changes=changes,
            )

from boards.models import BoardActivity, CardActivity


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
    ):
        """
        Create an activity visible in the board activity feed.
        """

        return BoardActivity.objects.create(
            board=board,
            actor=actor,
            action=action,
            description=description,
            field_name=field_name,
            old_value=str(old_value) if old_value is not None else "",
            new_value=str(new_value) if new_value is not None else "",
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
    ):
        """
        Create an activity related to a specific card.
        """

        return CardActivity.objects.create(
            card=card,
            actor=actor,
            action=action,
            description=description,
            field_name=field_name,
            old_value=str(old_value) if old_value is not None else "",
            new_value=str(new_value) if new_value is not None else "",
        )

    @staticmethod
    def log_card_event(
        card,
        actor,
        action,
        description,
        field_name="",
        old_value="",
        new_value="",
    ):
        """
        Save the activity both in the board feed and card history.
        """

        ActivityService.log_board(
            board=card.board,
            actor=actor,
            action=action,
            description=description,
            field_name=field_name,
            old_value=old_value,
            new_value=new_value,
        )

        ActivityService.log_card(
            card=card,
            actor=actor,
            action=action,
            description=description,
            field_name=field_name,
            old_value=old_value,
            new_value=new_value,
        )

    @staticmethod
    def log_card_update(card, actor, old_values, new_values):
        """
        Compare card values and log only actual changes.
        """

        field_labels = {
            "title": "title",
            "description": "description",
            "priority": "priority",
            "assignee": "assignee",
            "board_list": "list",
            "position": "position",
            "sprint_number": "sprint",
            "story_point": "story point",
            "due_date": "due date",
            "is_archived": "archive status",
            "labels": "labels",
        }

        for field, old_value in old_values.items():
            new_value = new_values.get(field)

            if field == "position":
                continue

            if old_value == new_value:
                continue

            label = field_labels.get(field, field)

            if field == "board_list":
                action = "card.moved"
                description = (
                    f"Moved card '{card.title}' "
                    f"from '{old_value}' to '{new_value}'."
                )
            else:
                action = f"card.updated.{field}"
                description = (
                    f"Changed {label} of card '{card.title}' "
                    f"from '{old_value}' to '{new_value}'."
                )

            ActivityService.log_card_event(
                card=card,
                actor=actor,
                action=action,
                description=description,
                field_name=field,
                old_value=old_value,
                new_value=new_value,
            )

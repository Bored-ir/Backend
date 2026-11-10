from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Max, Prefetch, Q
from django.utils import timezone

from rest_framework.exceptions import (
    NotFound,
    PermissionDenied,
    ValidationError,
)

from boards.models import (
    Board,
    BoardMember,
    BoardList,
    Card,
    CardLabel,
)

from boards.services.activity_service import ActivityService

class BoardListService:

    # =====================================================
    # BOARD ACCESS
    # =====================================================

    @staticmethod
    def _get_accessible_board(user, board_id):
        """
        A board is accessible if the user owns it or is a member.

        Return 404 if the board does not exist or the user does
        not have access.
        """

        board = Board.objects.filter(
            pk=board_id,
        ).first()

        if board is None:
            raise NotFound("Board not found.")

        is_owner = board.owner_id == user.id

        is_member = BoardMember.objects.filter(
            board_id=board_id,
            user_id=user.id,
        ).exists()

        if not is_owner and not is_member:
            raise PermissionDenied("You do not have access to this board.")

        return (
            Board.objects
            .select_related("workspace", "owner")
            .get(pk=board_id)
        )

    @staticmethod
    def _ensure_can_manage_board(user, board):
        """
        Only the board owner and ADMIN members can create,
        update, or delete board lists.
        """

        if board.owner_id == user.id:
            return

        is_admin = BoardMember.objects.filter(
            board=board,
            user=user,
            role=BoardMember.Role.ADMIN,
        ).exists()

        if not is_admin:
            raise PermissionDenied(
                "You do not have permission to manage this board."
            )

    # =====================================================
    # MODEL VALIDATION
    # =====================================================

    @staticmethod
    def _validate_model(instance):
        """
        Convert Django model validation errors into DRF errors.
        """

        try:
            instance.full_clean()

        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise ValidationError(exc.message_dict)

            raise ValidationError({
                "detail": exc.messages,
            })

    # =====================================================
    # COMMON QUERYSETS
    # =====================================================

    @staticmethod
    def _active_cards_queryset():
        """
        Cards used by board responses.

        Checklist relations are prefetched to avoid additional
        database queries for every card.
        """

        return (
            Card.objects
            .filter(
                is_archived=False,
                board_list__is_archived=False,
            )
            .select_related(
                "board_list",
                "created_by_user",
                "assignee",
                "label_of_done",
            )
            .prefetch_related(
                "checklist__items",
                "labels",
            )
            .order_by("position", "id")
        )

    @staticmethod
    def _get_list_with_cards(board_list):
        """
        Return one board list with its active cards.
        """

        return (
            BoardList.objects
            .filter(pk=board_list.pk)
            .prefetch_related(
                Prefetch(
                    "cards",
                    queryset=BoardListService._active_cards_queryset(),
                    to_attr="api_cards",
                )
            )
            .get()
        )

    @staticmethod
    def _active_board_cards(board):
        return Card.objects.filter(
            board_list__board=board,
            board_list__is_archived=False,
            is_archived=False,
        )

    @staticmethod
    def _percentage(completed, total):
        if total == 0:
            return 0.0

        return round(
            (completed / total) * 100,
            2,
        )

    # =====================================================
    # FILTER OPTIONS
    # =====================================================

    @staticmethod
    def get_filter_options(user, board_id):

        board = BoardListService._get_accessible_board(
            user=user,
            board_id=board_id,
        )

        cards = BoardListService._active_board_cards(board)

        # -------------------------------------------------
        # PRIORITIES
        # -------------------------------------------------

        existing_priorities = set(
            cards.values_list(
                "priority",
                flat=True,
            ).distinct()
        )

        priorities = [
            {
                "value": value,
                "label": label,
            }
            for value, label in Card.Priority.choices
            if value in existing_priorities
        ]

        # -------------------------------------------------
        # CATEGORIES
        # -------------------------------------------------

        labels = list(CardLabel.objects.filter(board=board).values_list("name", flat=True))

        # -------------------------------------------------
        # STORY POINTS
        # -------------------------------------------------

        story_points = list(
            cards
            .exclude(story_point__isnull=True)
            .values_list(
                "story_point",
                flat=True,
            )
            .distinct()
            .order_by("story_point")
        )

        return {
            "board_id": board.id,
            "board_name": board.name,
            "board_category": board.category or None,
            "priorities": priorities,
            "labels": labels,
            "story_points": story_points,
        }

    # =====================================================
    # BOARD STATUS
    # =====================================================

    @staticmethod
    def get_board_status(user, board_id):

        board = BoardListService._get_accessible_board(
            user=user,
            board_id=board_id,
        )

        cards = BoardListService._active_board_cards(board)

        # -------------------------------------------------
        # WHOLE BOARD PROGRESS
        # -------------------------------------------------

        board_total_cards = cards.count()

        board_completed_cards = cards.filter(
            board_list__list_type=BoardList.ListType.DONE,
        ).count()

        board_progress = {
            "total_cards": board_total_cards,
            "completed_cards": board_completed_cards,
            "percentage": BoardListService._percentage(
                board_completed_cards,
                board_total_cards,
            ),
        }

        # -------------------------------------------------
        # FIND THE HIGHEST SPRINT NUMBER
        # -------------------------------------------------

        highest_sprint_number = board.current_sprint_number

        sprint_cards = cards.filter(
            sprint_number=highest_sprint_number,
        )

        sprint_total_cards = sprint_cards.count()

        sprint_completed_cards = sprint_cards.filter(
            board_list__list_type=BoardList.ListType.DONE,
        ).count()

        sprint_progress = {
            "total_cards": sprint_total_cards,
            "completed_cards": sprint_completed_cards,
            "percentage": BoardListService._percentage(
                sprint_completed_cards,
                sprint_total_cards,
            ),
        }

        # -------------------------------------------------
        # Sprint timing is owned by the board, including empty sprints.
        sprint_start_at = board.sprint_started_at

        now = timezone.now()

        elapsed_seconds = 0
        elapsed_days = 0
        sprint_day = None
        remaining_days = board.sprint_duration_days
        elapsed_percentage = 0.0

        duration_seconds = board.sprint_duration_days * 86400

        if sprint_start_at is not None:

            elapsed_seconds = max(
                int(
                    (now - sprint_start_at).total_seconds()
                ),
                0,
            )

            elapsed_days = elapsed_seconds // 86400
            sprint_day = elapsed_days + 1

            remaining_days = max(
                board.sprint_duration_days - elapsed_days,
                0,
            )

            if duration_seconds > 0:
                elapsed_percentage = round(
                    (elapsed_seconds / duration_seconds) * 100,
                    2,
                )

        is_sprint_overdue = (
            sprint_start_at is not None
            and elapsed_seconds > duration_seconds
        )

        # -------------------------------------------------
        # SPRINT CAPACITY
        #
        # None means unlimited capacity.
        # -------------------------------------------------

        capacity = board.sprint_capacity

        if capacity is None:

            remaining_capacity = None
            over_capacity_by = None
            capacity_percentage = None

        else:

            remaining_capacity = max(
                capacity - sprint_total_cards,
                0,
            )

            over_capacity_by = max(
                sprint_total_cards - capacity,
                0,
            )

            if capacity > 0:
                capacity_percentage = round(
                    (sprint_total_cards / capacity) * 100,
                    2,
                )
            else:
                capacity_percentage = None

        capacity_data = {
            "capacity": capacity,
            "cards_in_sprint": sprint_total_cards,
            "remaining_capacity": remaining_capacity,
            "over_capacity_by": over_capacity_by,
            "percentage": capacity_percentage,
        }

        return {
            "board_id": board.id,
            "board_name": board.name,
            "board_category": board.category,
            "board_created_at": board.created_at,
            "sprint_number": highest_sprint_number,
            "sprint_duration_days": board.sprint_duration_days,
            "sprint_start_at": sprint_start_at,
            "elapsed_seconds": elapsed_seconds,
            "elapsed_days": elapsed_days,
            "sprint_day": sprint_day,
            "remaining_days": remaining_days,
            "elapsed_percentage": elapsed_percentage,
            "is_sprint_overdue": is_sprint_overdue,
            "sprint_progress": sprint_progress,
            "board_progress": board_progress,
            "capacity": capacity_data,
        }

    # =====================================================
    # GET BOARD LISTS AND CARDS
    # =====================================================

    @staticmethod
    def get_board_lists(user, board_id, filters=None):

        board = BoardListService._get_accessible_board(
            user=user,
            board_id=board_id,
        )

        filters = filters or {}

        cards = BoardListService._active_cards_queryset().filter(
            board_list__board=board,
        )

        # -------------------------------------------------
        # SEARCH
        # -------------------------------------------------

        search = filters.get("search")

        if search:
            cards = cards.filter(
                Q(title__icontains=search) |
                Q(description__icontains=search)
            )

        # -------------------------------------------------
        # PRIORITY FILTER
        # -------------------------------------------------

        priority = filters.get("priority")

        if priority:
            cards = cards.filter(
                priority=priority,
            )

        # -------------------------------------------------
        # CATEGORY FILTER
        # -------------------------------------------------

        label = filters.get("label")

        if label:
            cards = cards.filter(labels__name__iexact=label).distinct()

        # -------------------------------------------------
        # STORY POINT FILTER
        # -------------------------------------------------

        story_point = filters.get("story_point")

        if story_point is not None:
            cards = cards.filter(
                story_point=story_point,
            )

        # -------------------------------------------------
        # BOARD LISTS
        #
        # All active lists are returned, even if no cards
        # in a particular list match the selected filters.
        # -------------------------------------------------

        board_lists = (
            BoardList.objects
            .filter(
                board=board,
                is_archived=False,
            )
            .order_by("position", "id")
            .prefetch_related(
                Prefetch(
                    "cards",
                    queryset=cards,
                    to_attr="api_cards",
                )
            )
        )

        return {
            "board": board,
            "lists": board_lists,
        }

    # =====================================================
    # CREATE BOARD LIST
    #
    # Creates an empty list.
    # No cards are created here.
    # =====================================================

    @staticmethod
    @transaction.atomic
    def create_board_list(user, board_id, validated_data):

        board = BoardListService._get_accessible_board(
            user=user,
            board_id=board_id,
        )

        BoardListService._ensure_can_manage_board(
            user=user,
            board=board,
        )

        board_list = BoardList(
            board=board,
            **dict(validated_data),
        )

        BoardListService._validate_model(board_list)
        board_list.save()
        ActivityService.log_board(
            board=board,
            actor=user,
            action="list.created",
            description=f"Created list '{board_list.name}'.",
            new_value=board_list.name,
        )

        return BoardListService._get_list_with_cards(
            board_list,
        )

    # =====================================================
    # UPDATE BOARD LIST
    #
    # Only name and position can be changed.
    # =====================================================

    @staticmethod
    @transaction.atomic
    def update_board_list(
        user,
        board_id,
        list_id,
        validated_data,
    ):

        board = BoardListService._get_accessible_board(
            user=user,
            board_id=board_id,
        )

        BoardListService._ensure_can_manage_board(
            user=user,
            board=board,
        )

        board_list = (
            BoardList.objects
            .select_for_update()
            .filter(
                pk=list_id,
                board=board,
            )
            .first()
        )

        if board_list is None:
            raise NotFound("Board list not found.")

        # Extra protection: the service itself also allows
        # only these two fields.
        allowed_fields = {
            "name",
            "position",
        }

        unexpected_fields = (
            set(validated_data.keys()) - allowed_fields
        )

        if unexpected_fields:
            raise ValidationError({
                field: ["This field cannot be updated."]
                for field in sorted(unexpected_fields)
            })

        if not validated_data:
            raise ValidationError({
                "detail": "Provide at least name or position to update."
            })
        old_values = {
            field: getattr(board_list, field)
            for field in validated_data
        }

        for field, value in validated_data.items():
            setattr(board_list, field, value)

        BoardListService._validate_model(board_list)
        board_list.save()

        for field, old_value in old_values.items():

            new_value = getattr(board_list, field)

            if old_value == new_value:
                continue

            if field == "position":
                action = "list.reordered"
                description = (
                    f"Changed position of list '{board_list.name}' "
                    f"from {old_value} to {new_value}."
                )
            else:
                action = f"list.updated.{field}"
                description = (
                    f"Changed {field} of list '{board_list.name}' "
                    f"from '{old_value}' to '{new_value}'."
                )

            ActivityService.log_board(
                board=board,
                actor=user,
                action=action,
                description=description,
                field_name=field,
                old_value=old_value,
                new_value=new_value,
            )
        for field, old_value in old_values.items():

            new_value = getattr(board_list, field)

            if old_value == new_value:
                continue

            ActivityService.log_board(
                board=board,
                actor=user,
                action=f"list.updated.{field}",
                description=(
                    f"Changed {field} of list "
                    f"'{board_list.name}' "
                    f"from '{old_value}' to '{new_value}'."
                ),
                field_name=field,
                old_value=old_value,
                new_value=new_value,
            )

        return BoardListService._get_list_with_cards(
            board_list,
        )

    # =====================================================
    # DELETE BOARD LIST
    #
    # All cards inside the list are deleted as well.
    # =====================================================

    @staticmethod
    @transaction.atomic
    def delete_board_list(user, board_id, list_id):

        board = BoardListService._get_accessible_board(
            user=user,
            board_id=board_id,
        )

        BoardListService._ensure_can_manage_board(
            user=user,
            board=board,
        )

        board_list = (
            BoardList.objects
            .select_for_update()
            .filter(
                pk=list_id,
                board=board,
            )
            .first()
        )

        if board_list is None:
            raise NotFound("Board list not found.")

        # Explicitly delete all cards in this list first.
        # Their dependent records are handled by their
        # existing ForeignKey on_delete configurations.
        ActivityService.log_board(
            board=board,
            actor=user,
            action="list.deleted",
            description=(
                f"Deleted list '{board_list.name}' "
                f"and its {board_list.cards.count()} cards."
            ),
            old_value=board_list.name,
        )
        board_list.cards.all().delete()

        # Delete the list itself.
        board_list.delete()

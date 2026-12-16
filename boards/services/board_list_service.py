
from datetime import timedelta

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
        A board is accessible if it is public, or the user owns it or is a member.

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

        if not is_owner and not is_member and not board.is_public:
            raise PermissionDenied(
                "You do not have access to this board."
            )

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
                "label_of_done",
            )
            .prefetch_related(
                "checklists__items",
                "labels",
                "assignees",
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
        """
        Return all non-archived cards belonging to active lists
        of the given board.
        """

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
        # LABELS
        # -------------------------------------------------

        labels = list(
            CardLabel.objects
            .filter(board=board)
            .values_list("name", flat=True)
        )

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
    def get_board_status(user, board_id, sprint_number=None):
        """
        Return board progress and the status of a selected sprint.

        Sprint selection:

        1. If sprint_number is provided, use that sprint.
        2. Otherwise, calculate the current sprint using:

           (days since original sprint start // sprint duration) + 1

        IMPORTANT:
        board.sprint_started_at must represent the original
        start date of sprint 1. It must not be reset when a new
        sprint starts.
        """

        # -------------------------------------------------
        # BOARD ACCESS
        # -------------------------------------------------

        board = BoardListService._get_accessible_board(
            user=user,
            board_id=board_id,
        )

        # -------------------------------------------------
        # VALIDATE SPRINT CONFIGURATION
        # -------------------------------------------------

        sprint_duration_days = board.sprint_duration_days

        if not sprint_duration_days or sprint_duration_days <= 0:
            raise ValidationError({
                "sprint_duration_days": (
                    "Sprint duration must be greater than zero."
                )
            })

        board_sprint_start_at = board.sprint_started_at

        if board_sprint_start_at is None:
            raise ValidationError({
                "sprint_started_at": (
                    "The board's original sprint start date is not set."
                )
            })

        if sprint_number is not None and sprint_number < 1:
            raise ValidationError({
                "sprint_number": (
                    "Sprint number must be greater than or equal to 1."
                )
            })

        # -------------------------------------------------
        # CALCULATE CURRENT SPRINT
        # -------------------------------------------------

        now = timezone.now()

        total_elapsed_seconds = max(
            int(
                (now - board_sprint_start_at).total_seconds()
            ),
            0,
        )

        days_since_sprint_start = (
            total_elapsed_seconds // 86400
        )

        calculated_current_sprint_number = (
            days_since_sprint_start // sprint_duration_days
        ) + 1

        # -------------------------------------------------
        # SELECT SPRINT
        #
        # Explicit sprint_number takes priority.
        # Otherwise, use the calculated current sprint.
        # -------------------------------------------------

        if sprint_number is not None:

            selected_sprint_number = sprint_number
            sprint_number_source = "query"

        else:

            selected_sprint_number = (
                calculated_current_sprint_number
            )
            sprint_number_source = "calculated"

        selected_sprint_is_current = (
            selected_sprint_number
            == calculated_current_sprint_number
        )

        # -------------------------------------------------
        # CALCULATE SELECTED SPRINT START DATE
        # -------------------------------------------------

        sprint_offset_days = (
            (selected_sprint_number - 1)
            * sprint_duration_days
        )

        sprint_start_at = (
            board_sprint_start_at
            + timedelta(days=sprint_offset_days)
        )

        # -------------------------------------------------
        # SELECTED SPRINT TIMING
        # -------------------------------------------------

        duration_seconds = sprint_duration_days * 86400

        is_sprint_started = now >= sprint_start_at

        elapsed_seconds = max(
            int(
                (now - sprint_start_at).total_seconds()
            ),
            0,
        )

        elapsed_days = elapsed_seconds // 86400

        # Sprint day is 1-based.
        # Before the selected sprint starts, it is 0.
        sprint_day = (
            elapsed_days + 1
            if is_sprint_started
            else 0
        )

        remaining_days = max(
            sprint_duration_days - elapsed_days,
            0,
        )

        if is_sprint_started:
            elapsed_percentage = round(
                (elapsed_seconds / duration_seconds) * 100,
                2,
            )
        else:
            elapsed_percentage = 0.0

        is_sprint_overdue = (
            is_sprint_started
            and elapsed_seconds >= duration_seconds
        )

        # -------------------------------------------------
        # ACTIVE BOARD CARDS
        # -------------------------------------------------

        cards = BoardListService._active_board_cards(board)

        # -------------------------------------------------
        # WHOLE BOARD PROGRESS
        # -------------------------------------------------

        board_total_cards = cards.count()

        board_completed_cards = cards.filter(is_completed=True).count()

        board_progress = {
            "total_cards": board_total_cards,
            "completed_cards": board_completed_cards,
            "percentage": BoardListService._percentage(
                board_completed_cards,
                board_total_cards,
            ),
        }

        # -------------------------------------------------
        # SELECTED SPRINT CARDS
        #
        # Only cards assigned to the selected sprint
        # are used for sprint progress and capacity.
        # -------------------------------------------------

        sprint_cards = (
            cards
            .filter(
                sprint_number=selected_sprint_number,
            )
            .select_related(
                "board_list",
                "created_by_user",
                "label_of_done",
            )
            .prefetch_related(
                "checklists__items",
                "labels",
                "assignees",
            )
            .order_by("position", "id")
        )

        sprint_total_cards = sprint_cards.count()

        sprint_completed_cards = sprint_cards.filter(is_completed=True).count()

        sprint_progress = {
            "total_cards": sprint_total_cards,
            "completed_cards": sprint_completed_cards,
            "percentage": BoardListService._percentage(
                sprint_completed_cards,
                sprint_total_cards,
            ),
        }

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

        # -------------------------------------------------
        # RESPONSE
        # -------------------------------------------------

        return {
            # Board information
            "board_id": board.id,
            "board_name": board.name,
            "board_category": board.category,
            "board_created_at": board.created_at,

            # Sprint selection
            "sprint_number": selected_sprint_number,
            "calculated_current_sprint_number": (
                calculated_current_sprint_number
            ),
            "sprint_number_source": sprint_number_source,
            "selected_sprint_is_current": (
                selected_sprint_is_current
            ),

            # Sprint dates
            "sprint_duration_days": sprint_duration_days,
            "board_sprint_start_at": board_sprint_start_at,
            "sprint_start_at": sprint_start_at,
            "days_since_sprint_start": days_since_sprint_start,

            # Selected sprint timing
            "elapsed_seconds": elapsed_seconds,
            "elapsed_days": elapsed_days,
            "sprint_day": sprint_day,
            "remaining_days": remaining_days,
            "elapsed_percentage": elapsed_percentage,
            "is_sprint_started": is_sprint_started,
            "is_sprint_overdue": is_sprint_overdue,

            # Progress
            "sprint_progress": sprint_progress,
            "board_progress": board_progress,

            # Capacity
            "capacity": capacity_data,

            # Cards in selected sprint
            "sprint_cards": sprint_cards,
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
        # LABEL FILTER
        # -------------------------------------------------

        label = filters.get("label")

        if label:
            cards = cards.filter(
                labels__name__iexact=label
            ).distinct()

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
            target_type="list",
            target_id=board_list.pk,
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

        # =====================================================
    # UPDATE BOARD LIST
    #
    # Supports updating name and position.
    # Automatically shifts other lists when position changes.
    # =====================================================

    @staticmethod
    @transaction.atomic
    def update_board_list(
        user,
        board_id,
        list_id,
        validated_data,
    ):

        # -------------------------------------------------
        # BOARD ACCESS AND PERMISSIONS
        # -------------------------------------------------

        board = BoardListService._get_accessible_board(
            user=user,
            board_id=board_id,
        )

        BoardListService._ensure_can_manage_board(
            user=user,
            board=board,
        )

        # Lock the board to prevent concurrent reordering
        # operations on the same board.
        board = (
            Board.objects
            .select_for_update()
            .get(pk=board_id)
        )

        # -------------------------------------------------
        # GET BOARD LISTS
        # -------------------------------------------------

        board_lists = list(
            BoardList.objects
            .select_for_update()
            .filter(
                board=board,
                is_archived=False,
            )
            .order_by("position", "id")
        )

        board_list = next(
            (
                item for item in board_lists
                if item.id == list_id
            ),
            None,
        )

        if board_list is None:
            raise NotFound("Board list not found.")

        # -------------------------------------------------
        # VALIDATE INPUT
        # -------------------------------------------------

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
                "detail": "Provide at least one field to update."
            })

        # -------------------------------------------------
        # SAVE OLD VALUES
        # -------------------------------------------------

        old_name = board_list.name
        old_position = board_list.position

        new_name = validated_data.get(
            "name",
            old_name,
        )

        new_position = validated_data.get(
            "position",
            old_position,
        )

        # -------------------------------------------------
        # VALIDATE NEW POSITION
        # -------------------------------------------------

        total_lists = len(board_lists)

        if (
            "position" in validated_data
            and new_position >= total_lists
        ):
            raise ValidationError({
                "position": (
                    f"Position must be between 0 and "
                    f"{total_lists - 1}."
                )
            })

        # -------------------------------------------------
        # UPDATE NAME
        # -------------------------------------------------

        if new_name != old_name:

            board_list.name = new_name

            BoardListService._validate_model(
                board_list,
            )

            board_list.save(
                update_fields=["name"],
            )

            ActivityService.log_board(
                board=board,
                actor=user,
                action="list.updated.name",
                target_type="list",
                target_id=board_list.pk,
                description=(
                    f"Changed list name from "
                    f"'{old_name}' to '{new_name}'."
                ),
                field_name="name",
                old_value=old_name,
                new_value=new_name,
            )

        # -------------------------------------------------
        # REORDER LISTS
        # -------------------------------------------------

        if new_position != old_position:

            # Create the desired final order in memory.
            #
            # Example:
            # A, B, C, D
            #
            # Move A from 0 to 2:
            # B, C, A, D

            board_lists.remove(board_list)

            board_lists.insert(
                new_position,
                board_list,
            )

            # -------------------------------------------------
            # TEMPORARY POSITIONS
            #
            # Move all active lists to unique temporary
            # positions first. This avoids unique constraint
            # conflicts while changing their final positions.
            # -------------------------------------------------

            max_position = (
                BoardList.objects
                .filter(board=board)
                .aggregate(
                    max_position=Max("position"),
                )["max_position"]
            )

            temporary_start = (
                max_position if max_position is not None else -1
            ) + total_lists + 1

            for index, item in enumerate(board_lists):
                item.position = temporary_start + index

            BoardList.objects.bulk_update(
                board_lists,
                ["position"],
            )

            # -------------------------------------------------
            # APPLY FINAL POSITIONS
            # -------------------------------------------------

            for index, item in enumerate(board_lists):
                item.position = index

            BoardList.objects.bulk_update(
                board_lists,
                ["position"],
            )

        # -------------------------------------------------
        # RETURN UPDATED LIST WITH CARDS
        # -------------------------------------------------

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
        ActivityService.log_board(
            board=board,
            actor=user,
            action="list.deleted",
            target_type="list",
            target_id=board_list.pk,
            description=(
                f"Deleted list '{board_list.name}' "
                f"and its {board_list.cards.count()} cards."
            ),
            old_value=board_list.name,
        )

        board_list.cards.all().delete()

        # Delete the list itself.
        board_list.delete()

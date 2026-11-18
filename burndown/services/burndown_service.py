from datetime import timedelta

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from boards.models import Board, BoardMember
from burndown.models import BurndownSprintAccess


class BurndownService:
    """Board permissions and sprint calendar calculations for burndown APIs."""

    @staticmethod
    def get_board_context(user, board_id):
        board = get_object_or_404(Board.objects.select_related("owner"), pk=board_id)
        membership = BoardMember.objects.filter(board=board, user=user).first()
        is_member = board.owner_id == user.pk or membership is not None
        is_admin = board.owner_id == user.pk or (
            membership is not None and membership.role == BoardMember.Role.ADMIN
        )
        return board, is_member, is_admin

    @staticmethod
    def get_sprint_period(board, sprint_number):
        """Calculate sprint dates from the fixed start date of sprint one."""
        if board.sprint_duration_days <= 0:
            raise ValidationError({
                "sprint_duration_days": "Sprint duration must be greater than zero."
            })
        if sprint_number < 1:
            raise ValidationError({"sprint_number": "Sprint number must be positive."})
        if board.sprint_started_at is None:
            raise ValidationError({"sprint_started_at": "Sprint start date is not set."})

        start = board.sprint_started_at + timedelta(
            days=(sprint_number - 1) * board.sprint_duration_days
        )
        end = start + timedelta(days=board.sprint_duration_days)
        local_start = timezone.localtime(start)
        local_end = timezone.localtime(end)
        return start, end, local_start.date(), local_end.date() - timedelta(days=1)

    @staticmethod
    def get_sprint_access_state(board, sprint_number):
        access = BurndownSprintAccess.objects.filter(
            board=board, sprint_number=sprint_number
        ).values_list("access_state", flat=True).first()
        # New sprints default to editable; configured sprint states are stored
        # independently and remain unchanged when the board advances.
        return access or BurndownSprintAccess.AccessState.EDITABLE

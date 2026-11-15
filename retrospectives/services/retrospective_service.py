from datetime import timedelta

from django.shortcuts import get_object_or_404

from boards.models import Board, BoardMember


class RetrospectiveService:
    """Board access and sprint date helpers for retrospective operations."""

    @staticmethod
    def get_board_context(user, board_id):
        board = get_object_or_404(Board, pk=board_id)
        membership = BoardMember.objects.filter(board=board, user=user).first()
        is_member = board.owner_id == user.pk or membership is not None
        is_admin = board.owner_id == user.pk or (
            membership is not None and membership.role == BoardMember.Role.ADMIN
        )
        return board, is_member, is_admin

    @staticmethod
    def can_view(retrospective, is_admin):
        return is_admin or retrospective.is_visible

    @staticmethod
    def get_sprint_date(board, sprint_number):
        return (
            board.sprint_started_at
            + timedelta(days=board.sprint_duration_days * (sprint_number - 1))
        ).date()

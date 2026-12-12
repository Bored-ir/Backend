from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from boards.models import Board, BoardMember, Workspace
from boards.services.activity_service import ActivityService

class BoardService:
    """
    Board access and business logic for board operations.
    """

    UPDATE_ALLOWED_FIELDS = frozenset(
        {
            "name",
            "description",
            "sprint_duration_days",
            "sprint_started_at",
            "category",
            "icon_id",
            "cover_image_id",
            "is_archived",
            "is_public",
        }
    )

    @staticmethod
    def get_boards(user):
        """
        Return only boards owned by the authenticated user.
        """
        return (
            Board.objects
            .filter(owner=user)
            .select_related("workspace", "owner")
            .order_by("-updated_at", "-id")
        )

    @staticmethod
    def get_board(user, board_id):
        """
        Return a board only if the authenticated user owns it.

        A board belonging to another user is treated as not found.
        """
        return (
            Board.objects
            .select_related("workspace", "owner")
            .get(
                id=board_id,
                owner=user,
            )
        )

    @staticmethod
    def get_accessible_board(user, board_id):
        """Return a board the user owns, belongs to, or can publicly view."""
        board = Board.objects.filter(id=board_id).first()
        if board is None:
            raise Board.DoesNotExist
        if (
            board.owner_id != user.pk
            and not board.is_public
            and not BoardMember.objects.filter(board=board, user=user).exists()
        ):
            raise PermissionDenied("You do not have access to this board.")
        return Board.objects.select_related("workspace", "owner").get(pk=board_id)

    @staticmethod
    def get_editable_board(user, board_id):
        """Return a board if the user owns it or is a board admin."""
        board = (
            Board.objects
            .select_related("workspace", "owner")
            .filter(id=board_id)
            .first()
        )
        if board is None:
            raise Board.DoesNotExist
        if board.owner_id == user.pk:
            return board
        if BoardMember.objects.filter(
            board_id=board_id,
            user_id=user.pk,
            role=BoardMember.Role.ADMIN,
        ).exists():
            return board
        if BoardMember.objects.filter(board_id=board_id, user_id=user.pk).exists():
            raise PermissionDenied("Board members cannot edit board settings.")
        raise PermissionDenied("You do not have permission to manage this board.")

    @staticmethod
    @transaction.atomic
    def create_board(user, validated_data):
        """
        Create a board in a workspace owned by the user.

        The initial sprint number is always 1.
        The initial archive state is always False.
        """

        data = dict(validated_data)
        workspace = data.pop("workspace", None)

        if workspace is None:
            raise ValueError(
                "A workspace is required to create a board."
            )

        if workspace.owner_id != user.pk:
            raise Workspace.DoesNotExist(
                "Workspace not found."
            )

        board = Board.objects.create(
            workspace=workspace,
            owner=user,
            current_sprint_number=1,
            sprint_started_at=timezone.now(),
            is_archived=False,
            **data,
        )

        ActivityService.log_board(
            board=board,
            actor=user,
            action="board.created",
            description=f"Created board '{board.name}'.",
            new_value=board.name,
        )

        return board

    @staticmethod
    @transaction.atomic
    def update_board(user, board_id, validated_data):
        """
        Update an existing board owned by the user or managed by a board admin.

        Workspace, owner, current sprint number, and other
        non-editable fields cannot be modified.
        """

        data = dict(validated_data)

        disallowed_fields = (
            set(data.keys())
            - BoardService.UPDATE_ALLOWED_FIELDS
        )

        if disallowed_fields:
            raise ValueError(
                "The following fields cannot be updated: "
                + ", ".join(sorted(disallowed_fields))
            )

        board = BoardService.get_editable_board(
            user=user,
            board_id=board_id,
        )
        if board.owner_id != user.pk and {"name", "description"} & set(data):
            raise PermissionDenied(
                "Only the board owner can change its name or description."
            )
        if board.owner_id != user.pk and "is_public" in data:
            raise PermissionDenied(
                "Only the board owner can change its visibility."
            )
        board = Board.objects.select_for_update().select_related("workspace", "owner").get(pk=board.pk)
        old_current_sprint_number = board.current_sprint_number
        old_values = {field: getattr(board, field) for field in data}
        for field, value in data.items():
            setattr(board, field, value)

        if {"sprint_started_at", "sprint_duration_days"} & set(data):
            if board.sprint_duration_days <= 0:
                raise ValueError("Sprint duration must be greater than zero.")
            elapsed_seconds = max(
                int((timezone.now() - board.sprint_started_at).total_seconds()),
                0,
            )
            board.current_sprint_number = (
                elapsed_seconds // (board.sprint_duration_days * 86400)
            ) + 1
            data["current_sprint_number"] = board.current_sprint_number
            old_values["current_sprint_number"] = old_current_sprint_number

        if data:
            board.save(
                update_fields=[
                    *data.keys(),
                    "updated_at",
                ]
            )
            for field, old_value in old_values.items():
                new_value = getattr(board, field)
                if old_value == new_value:
                    continue
                ActivityService.log_board(
                    board=board,
                    actor=user,
                    action=f"board.updated.{field}",
                    description=(
                        f"Changed board {field} "
                        f"from '{old_value}' to '{new_value}'."
                    ),
                    field_name=field,
                    old_value=old_value,
                    new_value=new_value,
                )
        

        return board

    @staticmethod
    @transaction.atomic
    def delete_board(user, board_id):
        """
        Delete a board only if it belongs to the user.

        Related records configured for cascade deletion may
        also be deleted by the database through Django.
        """

        board = BoardService.get_board(
            user=user,
            board_id=board_id,
        )

        board.delete()

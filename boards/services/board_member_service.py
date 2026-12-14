import random

from django.db import transaction

from boards.avatar_colors import AVATAR_BACKGROUND_COLORS
from boards.models import Board, BoardMember


@transaction.atomic
def get_or_create_board_member(*, board, user, defaults):
    """Create membership with a color unused by other board profiles when possible."""
    locked_board = Board.objects.select_for_update().get(pk=board.pk)
    membership = BoardMember.objects.filter(board=locked_board, user=user).first()
    if membership:
        return membership, False

    used_colors = set(
        BoardMember.objects.filter(board=locked_board).values_list(
            "avatar_color", flat=True
        )
    )
    used_colors.add(locked_board.owner_avatar_color)
    available_colors = [
        color for color in AVATAR_BACKGROUND_COLORS if color not in used_colors
    ]
    chosen_color = random.choice(available_colors or AVATAR_BACKGROUND_COLORS)

    membership = BoardMember.objects.create(
        board=locked_board,
        user=user,
        avatar_color=chosen_color,
        **defaults,
    )
    return membership, True

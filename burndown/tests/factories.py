from django.db.models import Max

from boards.models import BoardList, Card
from burndown.models import BurndownSprintAccess
from boards.tests.factories import (
    create_board,
    create_board_member,
    create_user,
    create_workspace,
)


def create_burndown_board(owner, *, access="editable", duration=14):
    workspace = create_workspace(owner, "Burndown workspace")
    board = create_board(owner, workspace, "Burndown board")
    board.sprint_duration_days = duration
    board.save(update_fields=["sprint_duration_days"])
    BurndownSprintAccess.objects.create(
        board=board,
        sprint_number=1,
        access_state=access,
    )
    return board


def create_burndown_card(board, creator, *, sprint=1, points=3, completed=False):
    board_list = BoardList.objects.create(board=board, name="Anything")
    next_card_number = (
        Card.objects.filter(board=board).aggregate(max_number=Max("card_number"))["max_number"]
        or 0
    ) + 1
    return Card.objects.create(
        board=board,
        board_list=board_list,
        card_number=next_card_number,
        title="Burndown card",
        created_by_user=creator,
        sprint_number=sprint,
        story_point=points,
        is_completed=completed,
    )


__all__ = ["create_burndown_board", "create_burndown_card", "create_user", "create_board_member"]

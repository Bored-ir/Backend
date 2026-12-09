from boards.models import BoardList, Card
from boards.tests.factories import BoardFactory, BoardMemberFactory, UserFactory


def create_burndown_board(owner, *, name="Burndown Board"):
    return BoardFactory(owner=owner, name=name)


def create_card(board, creator, *, sprint_number=1, story_point=1, is_completed=False):
    board_list, _ = BoardList.objects.get_or_create(board=board, name="To do")
    return Card.objects.create(
        board=board,
        board_list=board_list,
        card_number=board.next_card_number,
        title=f"Card {board.next_card_number}",
        created_by_user=creator,
        sprint_number=sprint_number,
        story_point=story_point,
        is_completed=is_completed,
    )


create_board_member = BoardMemberFactory
create_user = UserFactory

__all__ = ["create_burndown_board", "create_board_member", "create_card", "create_user"]

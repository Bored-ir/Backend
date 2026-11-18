from boards.tests.factories import (
    create_board,
    create_board_member,
    create_user,
    create_workspace,
)
from retrospectives.models import Retrospective, RetrospectiveList


def create_retrospective_board(owner, *, name="Retrospective Board"):
    workspace = create_workspace(owner, name=f"{name} Workspace")
    return create_board(owner, workspace, name=name)


def create_retrospective(board, owner, *, sprint_number=1, **fields):
    return Retrospective.objects.create(
        board=board,
        user=owner,
        sprint_number=sprint_number,
        **fields,
    )


def create_retrospective_list(retrospective, *, name="Feedback"):
    return RetrospectiveList.objects.create(retrospective=retrospective, name=name)


__all__ = [
    "create_board_member",
    "create_retrospective",
    "create_retrospective_board",
    "create_retrospective_list",
    "create_user",
]

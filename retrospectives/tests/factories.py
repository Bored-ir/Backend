from boards.tests.factories import (
    BoardFactory,
    BoardMemberFactory,
    UserFactory,
    WorkspaceFactory,
)
from retrospectives.models import (
    Retrospective,
    RetrospectiveEntry,
    RetrospectiveList,
    RetrospectiveReaction,
)


def create_retrospective_board(owner, *, name="Retrospective Board"):
    workspace = WorkspaceFactory(owner=owner, name=f"{name} Workspace")
    return BoardFactory(owner=owner, workspace=workspace, name=name)


def create_retrospective(board, owner, *, sprint_number=1, **fields):
    return Retrospective.objects.create(
        board=board,
        user=owner,
        sprint_number=sprint_number,
        **fields,
    )


def create_retrospective_list(retrospective, *, name="Feedback", **fields):
    return RetrospectiveList.objects.create(
        retrospective=retrospective,
        name=name,
        **fields,
    )


def create_entry(
    retrospective_list,
    user,
    *,
    content="Retrospective comment",
    **fields,
):
    return RetrospectiveEntry.objects.create(
        retrospective_list=retrospective_list,
        created_by_user=user,
        content=content,
        **fields,
    )


def create_reaction(entry, user, *, reaction=RetrospectiveReaction.ReactionType.LIKE):
    return RetrospectiveReaction.objects.create(
        entry=entry,
        user=user,
        reaction=reaction,
    )


__all__ = [
    "BoardMemberFactory",
    "UserFactory",
    "create_retrospective",
    "create_retrospective_board",
    "create_retrospective_list",
    "create_entry",
    "create_reaction",
]

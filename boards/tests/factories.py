from django.contrib.auth import get_user_model

from boards.models import Board, BoardMember, Workspace


User = get_user_model()


def create_user(phone_number):
    return User.objects.create_user(
        phone_number=phone_number,
        password="TestPassword123!",
    )


def create_workspace(owner, name="Test Workspace"):
    return Workspace.objects.create(
        name=name,
        owner=owner,
    )


def create_board(
    owner,
    workspace,
    name="Test Board",
    description="Test board description",
):
    return Board.objects.create(
        owner=owner,
        workspace=workspace,
        name=name,
        description=description,
    )


def create_board_member(
    board,
    user,
    role=BoardMember.Role.OBSERVER,
):
    return BoardMember.objects.create(
        board=board,
        user=user,
        role=role,
    )
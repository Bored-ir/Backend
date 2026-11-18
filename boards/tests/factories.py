import factory

from django.contrib.auth import get_user_model

from boards.models import (
    Board,
    BoardMember,
    Workspace,
)


User = get_user_model()


class UserFactory(factory.django.DjangoModelFactory):

    class Meta:
        model = User

    phone_number = factory.Sequence(
        lambda n: f"0912000{n:04d}"
    )

    @classmethod
    def _create(cls, model_class, *args, **kwargs):
        return model_class.objects.create_user(
            *args,
            **kwargs,
        )


class WorkspaceFactory(factory.django.DjangoModelFactory):

    class Meta:
        model = Workspace

    owner = factory.SubFactory(UserFactory)

    name = factory.Sequence(
        lambda n: f"Workspace {n}"
    )


class BoardFactory(factory.django.DjangoModelFactory):

    class Meta:
        model = Board

    owner = factory.SubFactory(UserFactory)

    workspace = factory.SubFactory(
        WorkspaceFactory,
        owner=factory.SelfAttribute("..owner"),
    )

    name = factory.Sequence(
        lambda n: f"Board {n}"
    )

    description = "Test board description"


class BoardMemberFactory(factory.django.DjangoModelFactory):

    class Meta:
        model = BoardMember

    board = factory.SubFactory(BoardFactory)

    user = factory.SubFactory(UserFactory)

    role = BoardMember.Role.OBSERVER
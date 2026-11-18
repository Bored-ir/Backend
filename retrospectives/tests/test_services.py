from types import SimpleNamespace

from rest_framework.test import APITestCase

from boards.models import BoardMember
from boards.tests.factories import (
    BoardFactory,
    BoardMemberFactory,
    UserFactory,
    WorkspaceFactory,
)
from retrospectives.models import Retrospective, RetrospectiveEntry, RetrospectiveList, RetrospectiveReaction
from retrospectives.serializers.entry_serializers import RetrospectiveEntrySerializer
from retrospectives.serializers.list_serializers import RetrospectiveListSerializer


class RetrospectiveSerializerTests(APITestCase):
    def setUp(self):
        self.owner = UserFactory(phone_number="09121120001")
        self.member = UserFactory(phone_number="09121120002")
        workspace = WorkspaceFactory(owner=self.owner, name="Serializer workspace")
        board = BoardFactory(owner=self.owner, workspace=workspace, name="Serializer board")
        BoardMemberFactory(board=board, user=self.member, role=BoardMember.Role.OBSERVER)
        self.retrospective = Retrospective.objects.create(
            board=board,
            user=self.owner,
            sprint_number=1,
            is_visible=True,
        )
        self.list_item = RetrospectiveList.objects.create(
            retrospective=self.retrospective,
            name="Feedback",
        )

    def test_entry_serializer_returns_reaction_totals(self):
        entry = RetrospectiveEntry.objects.create(
            retrospective_list=self.list_item,
            content="Keep the review short",
            created_by_user=self.owner,
            status=RetrospectiveEntry.Status.ACCEPTED,
        )
        RetrospectiveReaction.objects.create(
            entry=entry,
            user=self.owner,
            reaction=RetrospectiveReaction.ReactionType.LIKE,
        )
        RetrospectiveReaction.objects.create(
            entry=entry,
            user=self.member,
            reaction=RetrospectiveReaction.ReactionType.DISLIKE,
        )

        data = RetrospectiveEntrySerializer(entry).data
        self.assertEqual(data["reactions"], {"like": 1, "dislike": 1})

    def test_list_serializer_hides_unreviewed_entries_from_regular_members(self):
        accepted = RetrospectiveEntry.objects.create(
            retrospective_list=self.list_item,
            content="Accepted feedback",
            created_by_user=self.member,
            status=RetrospectiveEntry.Status.ACCEPTED,
        )
        RetrospectiveEntry.objects.create(
            retrospective_list=self.list_item,
            content="Pending feedback",
            created_by_user=self.member,
            status=RetrospectiveEntry.Status.PENDING,
        )

        request = SimpleNamespace(user=self.member)
        data = RetrospectiveListSerializer(
            self.list_item, context={"request": request}
        ).data
        self.assertEqual([item["id"] for item in data["entries"]], [accepted.pk])


from datetime import timedelta

from django.test import TestCase

from boards.tests.factories import (
    BoardFactory,
    BoardMemberFactory,
    UserFactory,
    WorkspaceFactory,
)
from retrospectives.models import Retrospective
from retrospectives.services.retrospective_service import RetrospectiveService


class RetrospectiveServiceTests(TestCase):
    def setUp(self):
        self.owner = UserFactory(phone_number="09121130001")
        self.member = UserFactory(phone_number="09121130002")
        workspace = WorkspaceFactory(owner=self.owner, name="Service workspace")
        self.board = BoardFactory(owner=self.owner, workspace=workspace, name="Service board")
        BoardMemberFactory(board=self.board, user=self.member)

    def test_get_sprint_date_uses_board_sprint_settings(self):
        sprint_date = RetrospectiveService.get_sprint_date(self.board, 3)
        expected = (
            self.board.sprint_started_at
            + timedelta(days=2 * self.board.sprint_duration_days)
        ).date()
        self.assertEqual(sprint_date, expected)

    def test_board_context_identifies_admin_and_regular_member(self):
        _, owner_is_member, owner_is_admin = RetrospectiveService.get_board_context(
            self.owner, self.board.pk
        )
        _, member_is_member, member_is_admin = RetrospectiveService.get_board_context(
            self.member, self.board.pk
        )
        self.assertTrue(owner_is_member)
        self.assertTrue(owner_is_admin)
        self.assertTrue(member_is_member)
        self.assertFalse(member_is_admin)

    def test_only_admin_can_view_hidden_retrospective(self):
        retrospective = Retrospective.objects.create(
            board=self.board,
            user=self.owner,
            sprint_number=1,
            is_visible=False,
        )
        self.assertTrue(RetrospectiveService.can_view(retrospective, True))
        self.assertFalse(RetrospectiveService.can_view(retrospective, False))

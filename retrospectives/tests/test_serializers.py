from types import SimpleNamespace

from rest_framework.test import APITestCase

from boards.models import BoardMember
from boards.tests.factories import create_board, create_board_member, create_user, create_workspace
from retrospectives.models import Retrospective, RetrospectiveEntry, RetrospectiveList, RetrospectiveReaction
from retrospectives.serializers.entry_serializers import RetrospectiveEntrySerializer
from retrospectives.serializers.list_serializers import RetrospectiveListSerializer


class RetrospectiveSerializerTests(APITestCase):
    def setUp(self):
        self.owner = create_user("09121120001")
        self.member = create_user("09121120002")
        workspace = create_workspace(self.owner, "Serializer workspace")
        board = create_board(self.owner, workspace, "Serializer board")
        create_board_member(board, self.member, BoardMember.Role.OBSERVER)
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

from datetime import timedelta

from django.test import TestCase

from boards.tests.factories import create_board, create_board_member, create_user, create_workspace
from retrospectives.models import Retrospective
from retrospectives.services.retrospective_service import RetrospectiveService


class RetrospectiveServiceTests(TestCase):
    def setUp(self):
        self.owner = create_user("09121130001")
        self.member = create_user("09121130002")
        workspace = create_workspace(self.owner, "Service workspace")
        self.board = create_board(self.owner, workspace, "Service board")
        create_board_member(self.board, self.member)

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

from datetime import timedelta

from django.test import TestCase

from retrospectives.services.retrospective_service import RetrospectiveService
from retrospectives.tests.factories import (
    create_board_member,
    create_retrospective,
    create_retrospective_board,
    create_user,
)


class RetrospectiveServiceTests(TestCase):
    def setUp(self):
        self.owner = create_user("09124000001")
        self.member = create_user("09124000002")
        self.board = create_retrospective_board(self.owner)
        create_board_member(self.board, self.member)

    def test_sprint_date_uses_fixed_board_start_and_duration(self):
        expected = (
            self.board.sprint_started_at
            + timedelta(days=self.board.sprint_duration_days * 2)
        ).date()
        self.assertEqual(RetrospectiveService.get_sprint_date(self.board, 3), expected)

    def test_board_context_distinguishes_owner_and_member(self):
        _, owner_is_member, owner_is_admin = RetrospectiveService.get_board_context(
            self.owner, self.board.pk
        )
        _, member_is_member, member_is_admin = RetrospectiveService.get_board_context(
            self.member, self.board.pk
        )
        self.assertTrue(owner_is_member and owner_is_admin)
        self.assertTrue(member_is_member)
        self.assertFalse(member_is_admin)

    def test_hidden_retrospective_is_visible_only_to_admin(self):
        retrospective = create_retrospective(self.board, self.owner, is_visible=False)
        self.assertTrue(RetrospectiveService.can_view(retrospective, is_admin=True))
        self.assertFalse(RetrospectiveService.can_view(retrospective, is_admin=False))

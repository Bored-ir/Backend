from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from burndown.services.burndown_service import BurndownService
from burndown.tests.factories import create_burndown_board, create_user


class BurndownServiceTests(TestCase):
    def setUp(self):
        self.owner = create_user("09121150001")
        self.board = create_burndown_board(self.owner)

    def test_sprint_dates_are_based_on_fixed_sprint_one_anchor(self):
        start, end, start_date, end_date = BurndownService.get_sprint_period(self.board, 3)
        expected_start = self.board.sprint_started_at + timedelta(days=28)
        self.assertEqual(start, expected_start)
        self.assertEqual(end, expected_start + timedelta(days=14))
        self.assertEqual(start_date, timezone.localtime(expected_start).date())
        self.assertEqual((end_date - start_date).days, 13)

    def test_board_context_identifies_owner_member_and_admin(self):
        _, is_member, is_admin = BurndownService.get_board_context(self.owner, self.board.pk)
        self.assertTrue(is_member)
        self.assertTrue(is_admin)

    def test_non_positive_sprint_number_is_rejected(self):
        with self.assertRaises(ValidationError):
            BurndownService.get_sprint_period(self.board, 0)

    def test_non_positive_sprint_duration_is_rejected(self):
        self.board.sprint_duration_days = 0
        with self.assertRaises(ValidationError):
            BurndownService.get_sprint_period(self.board, 1)

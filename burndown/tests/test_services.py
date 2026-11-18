from datetime import timedelta

from django.test import TestCase
from rest_framework.exceptions import ValidationError

from burndown.models import BurndownSprintAccess
from burndown.services.burndown_service import BurndownService
from burndown.tests.factories import create_burndown_board, create_user


class BurndownServiceTests(TestCase):
    def setUp(self):
        self.owner = create_user("09123000001")
        self.board = create_burndown_board(self.owner)

    def test_sprint_period_is_calculated_from_sprint_one_start(self):
        _, _, start_date, end_date = BurndownService.get_sprint_period(self.board, 2)
        expected_start = self.board.sprint_started_at + timedelta(
            days=self.board.sprint_duration_days
        )
        self.assertEqual(start_date, expected_start.date())
        self.assertEqual(
            end_date,
            (expected_start + timedelta(days=self.board.sprint_duration_days)).date()
            - timedelta(days=1),
        )

    def test_unconfigured_sprint_access_defaults_to_editable(self):
        self.assertEqual(
            BurndownService.get_sprint_access_state(self.board, 2),
            BurndownSprintAccess.AccessState.EDITABLE,
        )

    def test_sprint_access_is_stored_per_sprint(self):
        BurndownSprintAccess.objects.create(
            board=self.board,
            sprint_number=1,
            access_state=BurndownSprintAccess.AccessState.VIEW_ONLY,
        )
        self.assertEqual(
            BurndownService.get_sprint_access_state(self.board, 1),
            BurndownSprintAccess.AccessState.VIEW_ONLY,
        )
        self.assertEqual(
            BurndownService.get_sprint_access_state(self.board, 2),
            BurndownSprintAccess.AccessState.EDITABLE,
        )

    def test_non_positive_sprint_number_is_rejected(self):
        with self.assertRaises(ValidationError):
            BurndownService.get_sprint_period(self.board, 0)

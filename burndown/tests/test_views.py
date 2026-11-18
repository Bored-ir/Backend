from datetime import timedelta

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from boards.models import BoardMember
from burndown.models import BurndownDailyEntry, BurndownSprintAccess
from burndown.services.burndown_service import BurndownService
from burndown.tests.factories import (
    create_board_member,
    create_burndown_board,
    create_burndown_card,
    create_user,
)


class BurndownAPITests(APITestCase):
    def setUp(self):
        self.owner = create_user("09121151001")
        self.admin = create_user("09121151002")
        self.member = create_user("09121151003")
        self.outsider = create_user("09121151004")
        self.board = create_burndown_board(self.owner)
        create_board_member(self.board, self.admin, BoardMember.Role.ADMIN)
        create_board_member(self.board, self.member)
        self.url = reverse("burndown:board-burndown", kwargs={"board_id": self.board.pk})
        self.access_url = reverse("burndown:board-burndown-access", kwargs={"board_id": self.board.pk})
        self.export_url = reverse("burndown:board-burndown-export", kwargs={"board_id": self.board.pk})
        self.report_date = BurndownService.get_sprint_period(self.board, 1)[2]

    def test_endpoint_requires_authentication_and_board_membership(self):
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_401_UNAUTHORIZED)
        self.client.force_authenticate(self.outsider)
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_403_FORBIDDEN)

    def test_get_returns_sprint_summary_cards_members_and_entries(self):
        self.board.current_sprint_number = 1
        self.board.save(update_fields=["current_sprint_number"])
        create_burndown_card(self.board, self.owner, points=5, completed=True)
        create_burndown_card(self.board, self.owner, points=3, completed=False)
        BurndownDailyEntry.objects.create(
            board=self.board,
            sprint_number=1,
            member=self.member,
            report_date=self.report_date,
            estimated=2,
        )
        self.client.force_authenticate(self.member)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["summary"]["total_cards"], 2)
        self.assertEqual(response.data["summary"]["completed_story_points"], 5)
        self.assertEqual(response.data["sprint"]["number"], 1)
        self.assertEqual(len(response.data["entries"]), 1)
        self.assertTrue(response.data["can_edit"])

    def test_member_can_submit_partial_entry_and_update_same_day(self):
        self.client.force_authenticate(self.member)
        first = self.client.post(self.url, {"report_date": self.report_date.isoformat(), "estimated": 4}, format="json")
        self.assertEqual(first.status_code, status.HTTP_201_CREATED, first.data)
        second = self.client.post(self.url, {"report_date": self.report_date.isoformat(), "done": 2, "description": "Progress"}, format="json")
        self.assertEqual(second.status_code, status.HTTP_200_OK, second.data)
        self.assertEqual(BurndownDailyEntry.objects.filter(board=self.board, member=self.member).count(), 1)
        self.assertEqual(second.data["estimated"], 4)
        self.assertEqual(second.data["done"], 2)

    def test_member_cannot_write_when_view_only_or_disabled(self):
        self.client.force_authenticate(self.member)
        for state in ("view_only", "disabled"):
            BurndownSprintAccess.objects.update_or_create(
                board=self.board,
                sprint_number=1,
                defaults={"access_state": state},
            )
            get_response = self.client.get(self.url)
            post_response = self.client.post(self.url, {"report_date": self.report_date.isoformat()}, format="json")
            self.assertEqual(post_response.status_code, status.HTTP_403_FORBIDDEN)
            self.assertEqual(get_response.status_code, status.HTTP_200_OK if state == "view_only" else status.HTTP_403_FORBIDDEN)

    def test_admin_can_change_access_state_and_write_in_disabled_state(self):
        BurndownSprintAccess.objects.update_or_create(
            board=self.board,
            sprint_number=1,
            defaults={"access_state": "disabled"},
        )
        self.client.force_authenticate(self.admin)
        response = self.client.patch(
            self.access_url,
            {"sprint_number": 1, "access_state": "view_only"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["sprint_number"], 1)
        self.assertEqual(response.data["access_state"], "view_only")

        BurndownSprintAccess.objects.update_or_create(
            board=self.board,
            sprint_number=1,
            defaults={"access_state": "disabled"},
        )
        response = self.client.post(self.url, {"report_date": self.report_date.isoformat()}, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def test_entry_date_must_be_inside_selected_sprint(self):
        self.client.force_authenticate(self.member)
        outside_date = self.report_date + timedelta(days=self.board.sprint_duration_days)
        response = self.client.post(self.url, {"report_date": outside_date.isoformat()}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_csv_export_contains_expected_columns_and_rows(self):
        BurndownDailyEntry.objects.create(
            board=self.board,
            sprint_number=1,
            member=self.member,
            report_date=self.report_date,
            estimated=4,
            done=2,
            description="Progress",
        )
        self.client.force_authenticate(self.member)
        response = self.client.get(self.export_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("text/csv", response["Content-Type"])
        self.assertIn("Date,Member,Estimated,Done,Description", response.content.decode("utf-8-sig"))
        self.assertIn("Progress", response.content.decode("utf-8-sig"))

    def test_admin_can_change_access_but_regular_member_cannot(self):
        self.client.force_authenticate(self.member)
        response = self.client.patch(
            self.access_url,
            {"sprint_number": 1, "access_state": "disabled"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_access_setting_is_independent_per_sprint(self):
        self.client.force_authenticate(self.admin)
        response = self.client.patch(
            self.access_url,
            {"sprint_number": 1, "access_state": "view_only"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

        self.client.force_authenticate(self.member)
        sprint_one = self.client.get(self.url, {"sprint_number": 1})
        sprint_two = self.client.get(self.url, {"sprint_number": 2})
        self.assertEqual(sprint_one.status_code, status.HTTP_200_OK)
        self.assertEqual(sprint_one.data["access_state"], "view_only")
        self.assertFalse(sprint_one.data["can_edit"])
        self.assertEqual(sprint_two.status_code, status.HTTP_200_OK)
        self.assertEqual(sprint_two.data["access_state"], "editable")
        self.assertTrue(sprint_two.data["can_edit"])

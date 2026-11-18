from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from burndown.models import BurndownDailyEntry
from burndown.services.burndown_service import BurndownService
from burndown.tests.factories import (
    create_burndown_board,
    create_board_member,
    create_card,
    create_user,
)


class BurndownAPITests(APITestCase):
    def setUp(self):
        self.owner = create_user("09123000011")
        self.member = create_user("09123000012")
        self.board = create_burndown_board(self.owner)
        create_board_member(self.board, self.member)
        self.url = reverse("burndown:board-burndown", kwargs={"board_id": self.board.pk})

    def test_member_gets_sprint_summary_and_cards(self):
        create_card(self.board, self.owner, story_point=5, is_completed=True)
        self.client.force_authenticate(user=self.member)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["summary"]["total_cards"], 1)
        self.assertEqual(response.data["summary"]["completed_story_points"], 5)
        self.assertTrue(response.data["cards"][0]["is_completed"])

    def test_member_can_submit_partial_daily_entry(self):
        self.client.force_authenticate(user=self.member)
        report_date = BurndownService.get_sprint_period(self.board, 1)[2]
        response = self.client.post(
            self.url,
            {"report_date": report_date.isoformat(), "estimated": 3},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["estimated"], 3)
        self.assertIsNone(response.data["done"])
        self.assertTrue(
            BurndownDailyEntry.objects.filter(
                board=self.board, member=self.member, report_date=report_date
            ).exists()
        )

    def test_view_only_sprint_allows_get_but_rejects_member_post(self):
        self.client.force_authenticate(user=self.owner)
        self.client.patch(
            reverse("burndown:board-burndown-access", kwargs={"board_id": self.board.pk}),
            {"sprint_number": 1, "access_state": "view_only"},
            format="json",
        )
        self.client.force_authenticate(user=self.member)
        get_response = self.client.get(self.url)
        post_response = self.client.post(
            self.url,
            {"report_date": BurndownService.get_sprint_period(self.board, 1)[2].isoformat()},
            format="json",
        )

        self.assertEqual(get_response.status_code, status.HTTP_200_OK)
        self.assertEqual(post_response.status_code, status.HTTP_403_FORBIDDEN)

    def test_disabled_sprint_is_hidden_from_member_but_visible_to_admin(self):
        access_url = reverse("burndown:board-burndown-access", kwargs={"board_id": self.board.pk})
        self.client.force_authenticate(user=self.owner)
        self.client.patch(
            access_url,
            {"sprint_number": 1, "access_state": "disabled"},
            format="json",
        )
        self.client.force_authenticate(user=self.member)
        member_response = self.client.get(self.url)
        self.client.force_authenticate(user=self.owner)
        admin_response = self.client.get(self.url)

        self.assertEqual(member_response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(admin_response.status_code, status.HTTP_200_OK)

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from retrospectives.models import Retrospective
from retrospectives.tests.factories import (
    create_board_member,
    create_retrospective,
    create_retrospective_board,
    create_user,
)


class RetrospectiveAPITests(APITestCase):
    def setUp(self):
        self.owner = create_user("09124000011")
        self.member = create_user("09124000012")
        self.board = create_retrospective_board(self.owner)
        create_board_member(self.board, self.member)
        self.board_url = reverse(
            "retrospectives:board-retrospectives", kwargs={"board_id": self.board.pk}
        )

    def test_admin_can_create_and_publish_retrospective_for_sprint(self):
        self.client.force_authenticate(user=self.owner)
        created = self.client.post(
            self.board_url,
            {"sprint_number": 2, "title": "Sprint 2 retro"},
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        retrospective = Retrospective.objects.get(pk=created.data["id"])
        self.assertEqual(retrospective.sprint_number, 2)
        detail_url = reverse(
            "retrospectives:retrospective-detail",
            kwargs={"retrospective_id": retrospective.pk},
        )
        self.client.force_authenticate(user=self.member)
        self.assertEqual(self.client.get(detail_url).status_code, status.HTTP_404_NOT_FOUND)

        self.client.force_authenticate(user=self.owner)
        published = self.client.patch(detail_url, {"is_visible": True}, format="json")
        self.assertEqual(published.status_code, status.HTTP_200_OK, published.data)
        self.client.force_authenticate(user=self.member)
        self.assertEqual(self.client.get(detail_url).status_code, status.HTTP_200_OK)

    def test_regular_member_cannot_create_retrospective(self):
        self.client.force_authenticate(user=self.member)
        response = self.client.post(self.board_url, {"title": "Not allowed"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_member_list_hides_unpublished_retrospectives(self):
        create_retrospective(self.board, self.owner, sprint_number=1, is_visible=False)
        create_retrospective(self.board, self.owner, sprint_number=2, is_visible=True)
        self.client.force_authenticate(user=self.member)
        response = self.client.get(self.board_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual([item["sprint_number"] for item in response.data], [2])

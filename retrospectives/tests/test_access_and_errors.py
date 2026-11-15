from datetime import date
from unittest.mock import patch

from django.db import OperationalError
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from boards.models import BoardMember
from boards.tests.factories import (
    create_board,
    create_board_member,
    create_user,
    create_workspace,
)
from retrospectives.models import (
    Retrospective,
    RetrospectiveEntry,
    RetrospectiveList,
    RetrospectiveReaction,
)


class RetrospectiveAccessAndErrorTests(APITestCase):
    def setUp(self):
        self.owner = create_user("09121140001")
        self.admin = create_user("09121140002")
        self.member = create_user("09121140003")
        self.outsider = create_user("09121140004")
        workspace = create_workspace(self.owner, "Error test workspace")
        self.board = create_board(self.owner, workspace, "Error test board")
        create_board_member(self.board, self.admin, BoardMember.Role.ADMIN)
        create_board_member(self.board, self.member)
        self.board_url = reverse(
            "retrospectives:board-retrospectives",
            kwargs={"board_id": self.board.pk},
        )

    def make_retrospective(self, **kwargs):
        return Retrospective.objects.create(
            board=self.board,
            user=self.owner,
            sprint_number=kwargs.pop("sprint_number", 1),
            **kwargs,
        )

    def test_non_board_user_cannot_be_assigned_as_list_manager(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(
            self.board_url,
            {"sprint_number": 2, "list_manager_ids": [self.outsider.pk]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Retrospective.objects.filter(board=self.board).exists())

    def test_admin_can_create_retro_for_explicit_sprint_and_date(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.post(
            self.board_url,
            {"sprint_number": 4, "sprint_date": "2026-03-12", "title": "Sprint 4"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["sprint_number"], 4)
        self.assertEqual(response.data["sprint_date"], date(2026, 3, 12).isoformat())

    def test_regular_member_cannot_change_visibility_or_managers(self):
        retrospective = self.make_retrospective(is_visible=True)
        url = reverse(
            "retrospectives:retrospective-detail",
            kwargs={"retrospective_id": retrospective.pk},
        )
        self.client.force_authenticate(user=self.member)
        response = self.client.patch(
            url,
            {"is_visible": False, "list_manager_ids": [self.member.pk]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        retrospective.refresh_from_db()
        self.assertTrue(retrospective.is_visible)
        self.assertFalse(retrospective.list_managers.exists())

    def test_regular_member_cannot_delete_retrospective(self):
        retrospective = self.make_retrospective(is_visible=False)
        url = reverse(
            "retrospectives:retrospective-detail",
            kwargs={"retrospective_id": retrospective.pk},
        )
        self.client.force_authenticate(user=self.member)

        response = self.client.delete(url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Retrospective.objects.filter(pk=retrospective.pk).exists())

    def test_admin_can_delete_retrospective_and_cascaded_content(self):
        retrospective = self.make_retrospective(is_visible=False)
        list_item = RetrospectiveList.objects.create(
            retrospective=retrospective,
            name="Keep",
        )
        entry = RetrospectiveEntry.objects.create(
            retrospective_list=list_item,
            content="A note",
            created_by_user=self.member,
        )
        RetrospectiveReaction.objects.create(
            entry=entry,
            user=self.admin,
            reaction=RetrospectiveReaction.ReactionType.LIKE,
        )
        url = reverse(
            "retrospectives:retrospective-detail",
            kwargs={"retrospective_id": retrospective.pk},
        )
        self.client.force_authenticate(user=self.admin)

        response = self.client.delete(url)

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Retrospective.objects.filter(pk=retrospective.pk).exists())
        self.assertFalse(RetrospectiveList.objects.filter(pk=list_item.pk).exists())
        self.assertFalse(RetrospectiveEntry.objects.filter(pk=entry.pk).exists())
        self.assertFalse(RetrospectiveReaction.objects.filter(entry_id=entry.pk).exists())

    def test_list_manager_cannot_manage_lists_before_retro_is_visible(self):
        retrospective = self.make_retrospective(is_visible=False)
        retrospective.list_managers.add(self.member)
        url = reverse(
            "retrospectives:retrospective-lists",
            kwargs={"retrospective_id": retrospective.pk},
        )
        self.client.force_authenticate(user=self.member)
        response = self.client.post(url, {"name": "Before reveal"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(RetrospectiveList.objects.filter(retrospective=retrospective).exists())

    def test_member_cannot_comment_before_retro_is_visible(self):
        retrospective = self.make_retrospective(is_visible=False)
        list_item = RetrospectiveList.objects.create(
            retrospective=retrospective,
            name="Ideas",
        )
        url = reverse(
            "retrospectives:retrospective-entries",
            kwargs={"list_id": list_item.pk},
        )
        self.client.force_authenticate(user=self.member)
        response = self.client.post(url, {"content": "A private note"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_missing_retro_and_review_targets_return_404(self):
        self.client.force_authenticate(user=self.owner)
        missing_board = self.client.get(
            reverse("retrospectives:board-retrospectives", kwargs={"board_id": 999999})
        )
        self.assertEqual(missing_board.status_code, status.HTTP_404_NOT_FOUND)
        missing_retro = self.client.get(
            reverse("retrospectives:retrospective-detail", kwargs={"retrospective_id": 999999})
        )
        self.assertEqual(missing_retro.status_code, status.HTTP_404_NOT_FOUND)

        review = self.client.post(
            reverse("retrospectives:retrospective-entry-review", kwargs={"entry_id": 999999}),
            {"status": "accepted"},
            format="json",
        )
        self.assertEqual(review.status_code, status.HTTP_404_NOT_FOUND)

        visible = self.make_retrospective(sprint_number=2, is_visible=True)
        missing_list = self.client.delete(
            reverse(
                "retrospectives:retrospective-list-detail",
                kwargs={"retrospective_id": visible.pk, "list_id": 999999},
            )
        )
        self.assertEqual(missing_list.status_code, status.HTTP_404_NOT_FOUND)

    @patch(
        "retrospectives.services.retrospective_service.get_object_or_404",
        side_effect=OperationalError("simulated database outage"),
    )
    def test_database_failure_reaches_client_as_500(self, _mock_get_object):
        self.client.force_authenticate(user=self.owner)
        self.client.raise_request_exception = False
        response = self.client.get(self.board_url)
        self.assertEqual(response.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)

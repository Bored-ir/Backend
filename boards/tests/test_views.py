from django.urls import reverse

from rest_framework import status
from rest_framework.test import APITestCase

from boards.models import BoardMember

from boards.tests.factories import (
    create_user,
    create_workspace,
    create_board,
    create_board_member,
)


class BoardDashboardAPITests(APITestCase):

    def setUp(self):
        self.owner = create_user("09120000011")
        self.admin = create_user("09120000012")
        self.observer = create_user("09120000013")

        self.workspace = create_workspace(
            owner=self.owner,
            name="Development Workspace",
        )

        # Namespace comes from app_name = "boards"
        # in boards/urls.py.
        self.url = reverse("boards:board-dashboard")

    def test_unauthenticated_user_cannot_access_dashboard(self):
        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_owner_can_access_dashboard(self):
        create_board(
            owner=self.owner,
            workspace=self.workspace,
            name="Backend Project",
        )

        self.client.force_authenticate(user=self.owner)

        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["total_board_count"],
            1,
        )

        self.assertEqual(
            len(response.data["workspaces"]),
            1,
        )

        self.assertEqual(
            response.data["workspaces"][0]["workspace_name"],
            "Development Workspace",
        )

    def test_user_without_boards_gets_empty_dashboard(self):
        self.client.force_authenticate(user=self.observer)

        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["total_board_count"],
            0,
        )

        self.assertEqual(
            response.data["workspaces"],
            [],
        )

    def test_member_can_access_dashboard(self):
        board = create_board(
            owner=self.owner,
            workspace=self.workspace,
            name="Shared Project",
        )

        create_board_member(
            board=board,
            user=self.admin,
            role=BoardMember.Role.ADMIN,
        )

        self.client.force_authenticate(user=self.admin)

        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["total_board_count"],
            1,
        )

    def test_dashboard_search_filters_boards(self):
        create_board(
            owner=self.owner,
            workspace=self.workspace,
            name="Backend Development",
        )

        create_board(
            owner=self.owner,
            workspace=self.workspace,
            name="Mobile Development",
        )

        self.client.force_authenticate(user=self.owner)

        response = self.client.get(
            self.url,
            {"search": "Backend"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["total_board_count"],
            1,
        )

    def test_manageable_filter_includes_admin_boards(self):
        board = create_board(
            owner=self.owner,
            workspace=self.workspace,
            name="Admin Board",
        )

        create_board_member(
            board=board,
            user=self.admin,
            role=BoardMember.Role.ADMIN,
        )

        self.client.force_authenticate(user=self.admin)

        response = self.client.get(
            self.url,
            {"access": "manageable"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["total_board_count"],
            1,
        )

    def test_manageable_filter_excludes_observer_boards(self):
        board = create_board(
            owner=self.owner,
            workspace=self.workspace,
        )

        create_board_member(
            board=board,
            user=self.observer,
            role=BoardMember.Role.OBSERVER,
        )

        self.client.force_authenticate(user=self.observer)

        response = self.client.get(
            self.url,
            {"access": "manageable"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["total_board_count"],
            0,
        )

    def test_invalid_access_parameter_returns_400(self):
        self.client.force_authenticate(user=self.owner)

        response = self.client.get(
            self.url,
            {"access": "invalid-value"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
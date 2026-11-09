from django.test import TestCase

from boards.models import BoardMember
from boards.services.board_dashboard_service import BoardDashboardService

from boards.tests.factories import (
    create_user,
    create_workspace,
    create_board,
    create_board_member,
)


class BoardDashboardServiceTests(TestCase):

    def setUp(self):
        """
        Runs before every test.

        Each test gets its own isolated database state.
        """

        self.owner = create_user("09120000001")
        self.admin = create_user("09120000002")
        self.observer = create_user("09120000003")

        self.workspace = create_workspace(
            owner=self.owner,
            name="Development Workspace",
        )

    def test_owner_can_see_owned_boards(self):
        """
        A user should see boards that they own.
        """

        board = create_board(
            owner=self.owner,
            workspace=self.workspace,
            name="Backend Project",
        )

        result = BoardDashboardService.get_dashboard(
            user=self.owner,
        )

        self.assertEqual(result["total_board_count"], 1)

        returned_boards = result["workspaces"][0]["boards"]

        self.assertEqual(len(returned_boards), 1)
        self.assertEqual(returned_boards[0].id, board.id)

    def test_member_can_see_joined_boards(self):
        """
        A user should see boards where they are a member.
        """

        board = create_board(
            owner=self.owner,
            workspace=self.workspace,
            name="Frontend Project",
        )

        create_board_member(
            board=board,
            user=self.admin,
            role=BoardMember.Role.ADMIN,
        )

        result = BoardDashboardService.get_dashboard(
            user=self.admin,
        )

        self.assertEqual(result["total_board_count"], 1)

        returned_board = result["workspaces"][0]["boards"][0]

        self.assertEqual(returned_board.id, board.id)

    def test_user_without_boards_gets_empty_result(self):
        """
        A user with no owned or joined boards should get an empty result.
        """

        result = BoardDashboardService.get_dashboard(
            user=self.observer,
        )

        self.assertEqual(result["total_board_count"], 0)
        self.assertEqual(result["workspaces"], [])

    def test_manageable_filter_includes_owned_boards(self):
        """
        The manageable filter should include boards owned by the user.
        """

        board = create_board(
            owner=self.owner,
            workspace=self.workspace,
        )

        result = BoardDashboardService.get_dashboard(
            user=self.owner,
            access="manageable",
        )

        self.assertEqual(result["total_board_count"], 1)

        returned_board = result["workspaces"][0]["boards"][0]

        self.assertEqual(returned_board.id, board.id)

    def test_manageable_filter_includes_admin_memberships(self):
        """
        Admin members should be able to see a board in manageable results.
        """

        board = create_board(
            owner=self.owner,
            workspace=self.workspace,
        )

        create_board_member(
            board=board,
            user=self.admin,
            role=BoardMember.Role.ADMIN,
        )

        result = BoardDashboardService.get_dashboard(
            user=self.admin,
            access="manageable",
        )

        self.assertEqual(result["total_board_count"], 1)

        returned_board = result["workspaces"][0]["boards"][0]

        self.assertEqual(returned_board.id, board.id)

    def test_manageable_filter_excludes_observer_memberships(self):
        """
        Observer members should not see the board in manageable results.
        """

        create_board_member(
            board=create_board(
                owner=self.owner,
                workspace=self.workspace,
            ),
            user=self.observer,
            role=BoardMember.Role.OBSERVER,
        )

        result = BoardDashboardService.get_dashboard(
            user=self.observer,
            access="manageable",
        )

        self.assertEqual(result["total_board_count"], 0)

    def test_search_filters_by_board_name(self):
        """
        Search should match board names.
        """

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

        result = BoardDashboardService.get_dashboard(
            user=self.owner,
            search="Backend",
        )

        self.assertEqual(result["total_board_count"], 1)

        returned_board = result["workspaces"][0]["boards"][0]

        self.assertEqual(returned_board.name, "Backend Development")

    def test_search_filters_by_workspace_name(self):
        """
        Search should also match workspace names.
        """

        second_workspace = create_workspace(
            owner=self.owner,
            name="Marketing Workspace",
        )

        create_board(
            owner=self.owner,
            workspace=self.workspace,
        )

        create_board(
            owner=self.owner,
            workspace=second_workspace,
        )

        result = BoardDashboardService.get_dashboard(
            user=self.owner,
            search="Marketing",
        )

        self.assertEqual(result["total_board_count"], 1)
        self.assertEqual(
            result["workspaces"][0]["workspace_name"],
            "Marketing Workspace",
        )

    def test_search_filters_by_board_description(self):
        """
        Search should match board descriptions.
        """

        create_board(
            owner=self.owner,
            workspace=self.workspace,
            description="This project is about Django development",
        )

        result = BoardDashboardService.get_dashboard(
            user=self.owner,
            search="Django",
        )

        self.assertEqual(result["total_board_count"], 1)

    def test_search_ignores_surrounding_whitespace(self):
        """
        The service strips whitespace before applying search.
        """

        create_board(
            owner=self.owner,
            workspace=self.workspace,
            name="Backend Development",
        )

        result = BoardDashboardService.get_dashboard(
            user=self.owner,
            search="  Backend  ",
        )

        self.assertEqual(result["total_board_count"], 1)
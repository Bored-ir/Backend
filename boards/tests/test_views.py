import pytest

from django.urls import reverse
from rest_framework.test import APIClient

from boards.tests.factories import (
    BoardFactory,
    BoardMemberFactory,
    UserFactory,
    WorkspaceFactory,
)


pytestmark = pytest.mark.django_db


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def user():
    return UserFactory()


@pytest.fixture
def authenticated_client(api_client, user):
    api_client.force_authenticate(user=user)
    return api_client


@pytest.fixture
def board(user):
    return BoardFactory(owner=user)


@pytest.fixture
def workspace(user):
    return WorkspaceFactory(owner=user)


# =========================================================
# BOARD DASHBOARD
# =========================================================

class TestBoardDashboardAPI:

    def test_requires_authentication(self, api_client):
        response = api_client.get(
            reverse("boards:board-dashboard")
        )

        assert response.status_code == 401

    def test_returns_owner_boards(
        self,
        authenticated_client,
        user,
    ):
        board = BoardFactory(owner=user)

        response = authenticated_client.get(
            reverse("boards:board-dashboard")
        )

        assert response.status_code == 200
        assert response.data

    def test_returns_member_boards(
        self,
        authenticated_client,
        user,
    ):
        board = BoardFactory()
        BoardMemberFactory(
            board=board,
            user=user,
        )

        response = authenticated_client.get(
            reverse("boards:board-dashboard")
        )

        assert response.status_code == 200
        assert response.data

    def test_returns_empty_dashboard_without_boards(
        self,
        authenticated_client,
    ):
        response = authenticated_client.get(
            reverse("boards:board-dashboard")
        )

        assert response.status_code == 200

    def test_search_filters_boards(
        self,
        authenticated_client,
        user,
    ):
        matching_board = BoardFactory(
            owner=user,
            name="Backend Project",
        )
        BoardFactory(
            owner=user,
            name="Mobile Project",
        )

        response = authenticated_client.get(
            reverse("boards:board-dashboard"),
            {"search": "Backend"},
        )

        assert response.status_code == 200

    def test_manageable_filter(
        self,
        authenticated_client,
        user,
    ):
        BoardFactory(owner=user)

        response = authenticated_client.get(
            reverse("boards:board-dashboard"),
            {"access": "manageable"},
        )

        assert response.status_code == 200

    def test_invalid_access_filter_returns_400(
        self,
        authenticated_client,
    ):
        response = authenticated_client.get(
            reverse("boards:board-dashboard"),
            {"access": "invalid"},
        )

        assert response.status_code == 400


# =========================================================
# LIST BOARDS
# =========================================================

class TestListBoardsAPI:

    def test_requires_authentication(self, api_client):
        response = api_client.get(
            reverse("boards:board-list")
        )

        assert response.status_code == 401

    def test_returns_only_owned_boards(
        self,
        authenticated_client,
        user,
    ):
        owned_board = BoardFactory(owner=user)
        BoardFactory()

        response = authenticated_client.get(
            reverse("boards:board-list")
        )

        assert response.status_code == 200
        assert len(response.data) == 1
        assert response.data[0]["id"] == owned_board.id

    def test_returns_empty_list_without_owned_boards(
        self,
        authenticated_client,
    ):
        response = authenticated_client.get(
            reverse("boards:board-list")
        )

        assert response.status_code == 200
        assert response.data == []


# =========================================================
# CREATE BOARD
# =========================================================

class TestCreateBoardAPI:

    def test_requires_authentication(self, api_client):
        response = api_client.post(
            reverse("boards:board-create"),
            {},
            format="json",
        )

        assert response.status_code == 401

    def test_invalid_payload_returns_400(
        self,
        authenticated_client,
    ):
        response = authenticated_client.post(
            reverse("boards:board-create"),
            {},
            format="json",
        )

        assert response.status_code == 400


# =========================================================
# RETRIEVE BOARD
# =========================================================

class TestRetrieveBoardAPI:

    def test_requires_authentication(
        self,
        api_client,
        board,
    ):
        response = api_client.get(
            reverse(
                "boards:board-detail",
                kwargs={"board_id": board.id},
            )
        )

        assert response.status_code == 401

    def test_owner_can_retrieve_board(
        self,
        authenticated_client,
        board,
    ):
        response = authenticated_client.get(
            reverse(
                "boards:board-detail",
                kwargs={"board_id": board.id},
            )
        )

        assert response.status_code == 200
        assert response.data["id"] == board.id

    def test_nonexistent_board_returns_404(
        self,
        authenticated_client,
    ):
        response = authenticated_client.get(
            reverse(
                "boards:board-detail",
                kwargs={"board_id": 999999},
            )
        )

        assert response.status_code == 404


# =========================================================
# BOARD MEMBERS
# =========================================================

class TestBoardMembersAPI:

    def test_requires_authentication(
        self,
        api_client,
        board,
    ):
        response = api_client.get(
            reverse(
                "boards:board-member-list",
                kwargs={"board_id": board.id},
            )
        )

        assert response.status_code == 401

    def test_owner_can_get_board_members(
        self,
        authenticated_client,
        board,
    ):
        response = authenticated_client.get(
            reverse(
                "boards:board-member-list",
                kwargs={"board_id": board.id},
            )
        )

        assert response.status_code == 200
        assert len(response.data) >= 1

    def test_response_includes_board_owner(
        self,
        authenticated_client,
        board,
    ):
        response = authenticated_client.get(
            reverse(
                "boards:board-member-list",
                kwargs={"board_id": board.id},
            )
        )

        assert response.status_code == 200

        owner_data = next(
            (
                item
                for item in response.data
                if item["member_id"] == board.owner_id
            ),
            None,
        )

        assert owner_data is not None
        assert owner_data["role"] == "owner"

    def test_response_includes_board_members(
        self,
        authenticated_client,
        board,
    ):
        member = UserFactory()

        BoardMemberFactory(
            board=board,
            user=member,
        )

        response = authenticated_client.get(
            reverse(
                "boards:board-member-list",
                kwargs={"board_id": board.id},
            )
        )

        assert response.status_code == 200

        member_ids = {
            item["member_id"]
            for item in response.data
        }

        assert member.id in member_ids


# =========================================================
# UPDATE BOARD
# =========================================================

class TestUpdateBoardAPI:

    def test_requires_authentication(
        self,
        api_client,
        board,
    ):
        response = api_client.patch(
            reverse(
                "boards:board-update",
                kwargs={"board_id": board.id},
            ),
            {"name": "Updated board"},
            format="json",
        )

        assert response.status_code == 401

    def test_owner_can_update_board_name(
        self,
        authenticated_client,
        board,
    ):
        response = authenticated_client.patch(
            reverse(
                "boards:board-update",
                kwargs={"board_id": board.id},
            ),
            {"name": "Updated board"},
            format="json",
        )

        assert response.status_code == 200

        board.refresh_from_db()

        assert board.name == "Updated board"

    def test_invalid_payload_returns_400(
        self,
        authenticated_client,
        board,
    ):
        response = authenticated_client.patch(
            reverse(
                "boards:board-update",
                kwargs={"board_id": board.id},
            ),
            {"unsupported_field": "value"},
            format="json",
        )

        assert response.status_code == 400

    def test_nonexistent_board_returns_404(
        self,
        authenticated_client,
    ):
        response = authenticated_client.patch(
            reverse(
                "boards:board-update",
                kwargs={"board_id": 999999},
            ),
            {"name": "Updated board"},
            format="json",
        )

        assert response.status_code == 404


# =========================================================
# DELETE BOARD
# =========================================================

class TestDeleteBoardAPI:

    def test_requires_authentication(
        self,
        api_client,
        board,
    ):
        response = api_client.delete(
            reverse(
                "boards:board-delete",
                kwargs={"board_id": board.id},
            )
        )

        assert response.status_code == 401

    def test_owner_can_delete_board(
        self,
        authenticated_client,
        board,
    ):
        board_id = board.id

        response = authenticated_client.delete(
            reverse(
                "boards:board-delete",
                kwargs={"board_id": board_id},
            )
        )

        assert response.status_code == 204

        from boards.models import Board

        assert not Board.objects.filter(pk=board_id).exists()

    def test_nonexistent_board_returns_404(
        self,
        authenticated_client,
    ):
        response = authenticated_client.delete(
            reverse(
                "boards:board-delete",
                kwargs={"board_id": 999999},
            )
        )

        assert response.status_code == 404


# =========================================================
# BOARD FILTER OPTIONS
# =========================================================

class TestBoardFilterOptionsAPI:

    def test_requires_authentication(
        self,
        api_client,
        board,
    ):
        response = api_client.get(
            reverse(
                "boards:board-filter-options",
                kwargs={"board_id": board.id},
            )
        )

        assert response.status_code == 401

    def test_owner_can_get_filter_options(
        self,
        authenticated_client,
        board,
    ):
        response = authenticated_client.get(
            reverse(
                "boards:board-filter-options",
                kwargs={"board_id": board.id},
            )
        )

        assert response.status_code == 200

    def test_nonexistent_board_returns_404(
        self,
        authenticated_client,
    ):
        response = authenticated_client.get(
            reverse(
                "boards:board-filter-options",
                kwargs={"board_id": 999999},
            )
        )

        assert response.status_code == 404


# =========================================================
# BOARD STATUS
# =========================================================

class TestBoardStatusAPI:

    def test_requires_authentication(
        self,
        api_client,
        board,
    ):
        response = api_client.get(
            reverse(
                "boards:board-status",
                kwargs={"board_id": board.id},
            )
        )

        assert response.status_code == 401

    def test_invalid_sprint_number_returns_400(
        self,
        authenticated_client,
        board,
    ):
        response = authenticated_client.get(
            reverse(
                "boards:board-status",
                kwargs={"board_id": board.id},
            ),
            {"sprint_number": 0},
        )

        assert response.status_code == 400

    def test_nonexistent_board_returns_404(
        self,
        authenticated_client,
    ):
        response = authenticated_client.get(
            reverse(
                "boards:board-status",
                kwargs={"board_id": 999999},
            )
        )

        assert response.status_code == 404


# =========================================================
# BOARD LISTS
# =========================================================

class TestBoardListsAPI:

    def test_requires_authentication(
        self,
        api_client,
        board,
    ):
        response = api_client.get(
            reverse(
                "boards:board-list-collection",
                kwargs={"board_id": board.id},
            )
        )

        assert response.status_code == 401

    def test_owner_can_get_board_lists(
        self,
        authenticated_client,
        board,
    ):
        response = authenticated_client.get(
            reverse(
                "boards:board-list-collection",
                kwargs={"board_id": board.id},
            )
        )

        assert response.status_code == 200

    def test_invalid_create_payload_returns_400(
        self,
        authenticated_client,
        board,
    ):
        response = authenticated_client.post(
            reverse(
                "boards:board-list-collection",
                kwargs={"board_id": board.id},
            ),
            {},
            format="json",
        )

        assert response.status_code == 400

    def test_nonexistent_board_returns_404(
        self,
        authenticated_client,
    ):
        response = authenticated_client.get(
            reverse(
                "boards:board-list-collection",
                kwargs={"board_id": 999999},
            )
        )

        assert response.status_code == 404


# =========================================================
# BOARD LIST DETAIL
# =========================================================

class TestBoardListDetailAPI:

    def test_requires_authentication(
        self,
        api_client,
        board,
    ):
        response = api_client.patch(
            reverse(
                "boards:board-list-detail",
                kwargs={
                    "board_id": board.id,
                    "list_id": 999999,
                },
            ),
            {"name": "Updated list"},
            format="json",
        )

        assert response.status_code == 401

    def test_nonexistent_list_returns_404(
        self,
        authenticated_client,
        board,
    ):
        response = authenticated_client.patch(
            reverse(
                "boards:board-list-detail",
                kwargs={
                    "board_id": board.id,
                    "list_id": 999999,
                },
            ),
            {"name": "Updated list"},
            format="json",
        )

        assert response.status_code == 404


# =========================================================
# BOARD ACTIVITIES
# =========================================================

class TestBoardActivitiesAPI:

    def test_requires_authentication(
        self,
        api_client,
        board,
    ):
        response = api_client.get(
            reverse(
                "boards:board-activities",
                kwargs={"board_id": board.id},
            )
        )

        assert response.status_code == 401

    def test_owner_can_get_activities(
        self,
        authenticated_client,
        board,
    ):
        response = authenticated_client.get(
            reverse(
                "boards:board-activities",
                kwargs={"board_id": board.id},
            )
        )

        assert response.status_code == 200
        assert response.data["count"] == 0
        assert response.data["results"] == []

    @pytest.mark.parametrize(
        "params",
        [
            {"limit": "invalid"},
            {"offset": "invalid"},
            {"limit": "0"},
            {"limit": "101"},
            {"offset": "-1"},
        ],
    )
    def test_invalid_pagination_returns_400(
        self,
        authenticated_client,
        board,
        params,
    ):
        response = authenticated_client.get(
            reverse(
                "boards:board-activities",
                kwargs={"board_id": board.id},
            ),
            params,
        )

        assert response.status_code == 400


# =========================================================
# WORKSPACE SIDEBAR
# =========================================================

class TestBoardWorkspaceSidebarAPI:

    def test_requires_authentication(
        self,
        api_client,
        workspace,
    ):
        response = api_client.get(
            reverse(
                "boards:board-workspace-sidebar",
                kwargs={"workspace_id": workspace.id},
            )
        )

        assert response.status_code == 401

    def test_workspace_owner_can_get_sidebar_boards(
        self,
        authenticated_client,
        workspace,
        user,
    ):
        BoardFactory(
            owner=user,
            workspace=workspace,
        )

        response = authenticated_client.get(
            reverse(
                "boards:board-workspace-sidebar",
                kwargs={"workspace_id": workspace.id},
            )
        )

        assert response.status_code == 200

    def test_nonexistent_workspace_returns_404(
        self,
        authenticated_client,
    ):
        response = authenticated_client.get(
            reverse(
                "boards:board-workspace-sidebar",
                kwargs={"workspace_id": 999999},
            )
        )

        assert response.status_code == 404

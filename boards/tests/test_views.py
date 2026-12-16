import json
from unittest.mock import patch

import pytest

from django.urls import reverse
from rest_framework.test import APIClient

from boards.models import BoardActivity, BoardList, BoardMember, Card, CardActivity, CardLabel
from boards.services.activity_service import ActivityService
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

    def test_card_title_change_records_old_and_new_titles(self, authenticated_client, board):
        board_list = BoardList.objects.create(board=board, name="Todo")
        card = Card.objects.create(board=board, board_list=board_list, created_by_user=board.owner,
                                   card_number=17, title="private new title")
        ActivityService.log_card_update(card, board.owner, {"title": "private old title"},
                                        {"title": card.title})
        response = authenticated_client.get(reverse("boards:board-activities", kwargs={"board_id": board.pk}))
        activity = response.data["results"][0]
        assert activity["description"] == "Changed card title from 'private old title' to 'private new title'."
        assert activity["old_value"] == "private old title"
        assert activity["new_value"] == "private new title"

    def test_card_update_captures_members_lists_labels_and_values(self, authenticated_client, board):
        first_list = BoardList.objects.create(board=board, name="Todo")
        second_list = BoardList.objects.create(board=board, name="Done")
        previous_user = UserFactory(display_name="Sara")
        next_user = UserFactory(display_name="Ali")
        previous_label = CardLabel.objects.create(board=board, name="Bug", color="#ff0000")
        next_label = CardLabel.objects.create(board=board, name="Feature", color="#00ff00")
        BoardMemberFactory(board=board, user=previous_user)
        BoardMemberFactory(board=board, user=next_user)
        card = Card.objects.create(board=board, board_list=first_list, created_by_user=board.owner,
                                   card_number=1, title="Fix login", priority="low")
        card.assignees.add(previous_user)
        card.labels.add(previous_label)
        response = authenticated_client.patch(
            reverse("boards:card-detail", kwargs={"card_id": card.pk}),
            {"title": "Fix signup", "board_list_id": second_list.pk, "priority": "high",
             "assignee_ids": [next_user.pk], "label_ids": [next_label.pk]}, format="json",
        )
        assert response.status_code == 200, response.data
        activities = {item.action: item for item in BoardActivity.objects.filter(board=board)}
        from boards.services.activity_service import activity_description
        descriptions = {action: activity_description(action, details=item.details) for action, item in activities.items()}
        assert descriptions["card.updated.title"] == "Changed card title from 'Fix login' to 'Fix signup'."
        assert descriptions["card.updated.priority"] == "Changed the priority of card 'Fix signup' from 'low' to 'high'."
        assert descriptions["card.moved"] == "Moved card 'Fix signup' from list 'Todo' to 'Done'."
        assert "added Ali" in descriptions["card.updated.assignee"]
        assert "removed Sara" in descriptions["card.updated.assignee"]
        assert "added Feature" in descriptions["card.updated.labels"]
        assert "removed Bug" in descriptions["card.updated.labels"]

    def test_card_title_snapshot_survives_rename_and_deletion(self, authenticated_client, board):
        board_list = BoardList.objects.create(board=board, name="Todo")
        card = Card.objects.create(board=board, board_list=board_list, created_by_user=board.owner,
                                   card_number=1, title="Original")
        ActivityService.log_card_event(card, board.owner, "card.created", "ignored")
        card.title = "Renamed"
        card.save(update_fields=["title"])
        card.delete()
        response = authenticated_client.get(reverse("boards:board-activities", kwargs={"board_id": board.pk}))
        assert response.data["results"][0]["description"] == "Created card 'Original'."

    def test_removed_member_name_is_shown_when_account_exists(self, authenticated_client, board):
        member = UserFactory(display_name="Sara")
        ActivityService.log_board(board, board.owner, "board.member_removed", "ignored",
                                  target_type="member", target_id=member.pk)
        response = authenticated_client.get(reverse("boards:board-activities", kwargs={"board_id": board.pk}))
        assert response.data["results"][0]["description"] == "Removed Sara from the board."

    def test_missing_card_has_safe_generic_description(self, authenticated_client, board):
        BoardActivity.objects.create(board=board, actor=board.owner, action="card.updated.title",
                                     target_type="card", target_id=99999999)
        response = authenticated_client.get(reverse("boards:board-activities", kwargs={"board_id": board.pk}))
        assert response.data["results"][0]["description"] == "Updated the card's title."

    def test_card_delete_rolls_back_activity_if_delete_fails(self, authenticated_client, board):
        board_list = BoardList.objects.create(board=board, name="Todo")
        card = Card.objects.create(board=board, board_list=board_list, created_by_user=board.owner,
                                   card_number=1, title="Card")
        with patch.object(Card, "delete", side_effect=RuntimeError("failure")):
            with pytest.raises(RuntimeError):
                authenticated_client.delete(reverse("boards:card-detail", kwargs={"card_id": card.pk}))
        assert Card.objects.filter(pk=card.pk).exists()
        assert not BoardActivity.objects.filter(board=board, action="card.deleted").exists()
        assert not CardActivity.objects.filter(card=card, action="card.deleted").exists()

    @pytest.mark.parametrize("is_public", [True, False])
    @pytest.mark.parametrize("role", [BoardMember.Role.ADMIN, BoardMember.Role.OBSERVER])
    def test_members_can_see_sanitized_history(self, api_client, board, is_public, role):
        board.is_public = is_public
        board.save(update_fields=["is_public"])
        member = BoardMemberFactory(board=board, role=role)
        BoardActivity.objects.create(
            board=board, actor=board.owner, action="board.updated.is_public",
            description="private secret", old_value="private secret", new_value="private secret",
        )
        api_client.force_authenticate(user=member.user)
        response = api_client.get(reverse("boards:board-activities", kwargs={"board_id": board.pk}))
        assert response.status_code == 200
        activity = response.data["results"][0]
        assert activity["description"] == "Updated the board's visibility."
        assert activity["old_value"] is None and activity["new_value"] is None
        assert "private secret" not in str(response.data)

    @pytest.mark.parametrize("is_public", [True, False])
    def test_outsiders_cannot_see_history(self, api_client, board, is_public):
        board.is_public = is_public
        board.save(update_fields=["is_public"])
        api_client.force_authenticate(user=UserFactory())
        response = api_client.get(reverse("boards:board-activities", kwargs={"board_id": board.pk}))
        assert response.status_code == 403

    def test_missing_board_returns_404(self, authenticated_client):
        response = authenticated_client.get(reverse("boards:board-activities", kwargs={"board_id": 99999999}))
        assert response.status_code == 404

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


# =========================================================
# BOARD LIST SEARCH AND MUTATIONS
# =========================================================

class TestBoardListWorkflowAPI:

    def board_lists_url(self, board):
        return reverse("boards:board-list-collection", kwargs={"board_id": board.pk})

    def board_list_url(self, board, board_list):
        return reverse(
            "boards:board-list-detail",
            kwargs={"board_id": board.pk, "list_id": board_list.pk},
        )

    def test_owner_creates_list_and_response_has_empty_cards(
        self, authenticated_client, board
    ):
        response = authenticated_client.post(
            self.board_lists_url(board),
            {"name": "Ready", "description": "Finished work", "position": 0},
            format="json",
        )

        assert response.status_code == 201
        assert response.data["name"] == "Ready"
        assert response.data["cards"] == []
        assert BoardList.objects.filter(board=board, name="Ready").exists()

    def test_regular_member_cannot_create_list(
        self, authenticated_client, board
    ):
        member = UserFactory()
        BoardMemberFactory(board=board, user=member)
        authenticated_client.force_authenticate(user=member)

        response = authenticated_client.post(
            self.board_lists_url(board), {"name": "Blocked"}, format="json"
        )

        assert response.status_code == 403
        assert not BoardList.objects.filter(board=board, name="Blocked").exists()

    def test_semantic_search_groups_matching_cards_by_board_list(
        self, authenticated_client, board, user
    ):
        from unittest.mock import patch

        first_list = BoardList.objects.create(board=board, name="Todo", position=0)
        second_list = BoardList.objects.create(board=board, name="Doing", position=1)
        first = Card.objects.create(
            board=board, board_list=first_list, created_by_user=user,
            card_number=1, title="Matching card",
        )
        Card.objects.create(
            board=board, board_list=second_list, created_by_user=user,
            card_number=2, title="Another result",
        )

        with patch(
            "boards.views.board_list_view.SemanticSearchService.search_cards",
            return_value=[first],
        ) as search:
            response = authenticated_client.get(
                self.board_lists_url(board),
                {"search": "similar work", "use_embedding": "true", "priority": "high"},
            )

        assert response.status_code == 200
        assert [item["id"] for item in response.data["lists"][0]["cards"]] == [first.pk]
        assert response.data["lists"][1]["cards"] == []
        search.assert_called_once_with(
            board_id=board.pk,
            query="similar work",
            filters={"priority": "high"},
        )

    def test_semantic_search_requires_nonempty_search(
        self, authenticated_client, board
    ):
        response = authenticated_client.get(
            self.board_lists_url(board), {"use_embedding": "true"}
        )

        assert response.status_code == 400
        assert "search" in response.data

    def test_semantic_search_provider_error_returns_503(
        self, authenticated_client, board
    ):
        from unittest.mock import patch
        from boards.services.semantic_search_service import SemanticSearchUnavailable

        with patch(
            "boards.views.board_list_view.SemanticSearchService.search_cards",
            side_effect=SemanticSearchUnavailable(),
        ):
            response = authenticated_client.get(
                self.board_lists_url(board),
                {"search": "similar work", "use_embedding": "true"},
            )

        assert response.status_code == 503

    def test_owner_can_update_and_delete_board_list(
        self, authenticated_client, board
    ):
        first = BoardList.objects.create(board=board, name="First", position=0)
        BoardList.objects.create(board=board, name="Second", position=1)

        updated = authenticated_client.patch(
            self.board_list_url(board, first), {"name": "Renamed"}, format="json"
        )
        deleted = authenticated_client.delete(self.board_list_url(board, first))

        assert updated.status_code == 200
        assert updated.data["name"] == "Renamed"
        assert deleted.status_code == 204
        assert not BoardList.objects.filter(pk=first.pk).exists()

    def test_list_update_rejects_unknown_fields(self, authenticated_client, board):
        board_list = BoardList.objects.create(board=board, name="First", position=0)

        response = authenticated_client.patch(
            self.board_list_url(board, board_list), {"color": "#ffffff"}, format="json"
        )

        assert response.status_code == 400


# =========================================================
# BOARD JSON EXPORT
# =========================================================

class TestBoardJSONExportAPI:

    @pytest.mark.parametrize("is_member", [True, False])
    def test_public_export_protects_activity(self, api_client, board, is_member):
        board.is_public = True
        board.save(update_fields=["is_public"])
        board_list = BoardList.objects.create(board=board, name="Todo")
        card = Card.objects.create(board=board, board_list=board_list, created_by_user=board.owner,
                                   card_number=1, title="Card", sprint_number=1)
        CardActivity.objects.create(card=card, actor=board.owner, action="card.comment.deleted",
                                    description="old secret", old_value="old secret")
        user = UserFactory()
        if is_member:
            BoardMemberFactory(board=board, user=user)
        api_client.force_authenticate(user=user)
        response = api_client.get(self.export_url(board))
        assert response.status_code == 200
        activities = json.loads(response.content)["sprints"][0]["lists"][0]["cards"][0]["activities"]
        assert len(activities) == int(is_member)
        assert b"old secret" not in response.content

    def export_url(self, board):
        return reverse("boards:board-export-json", kwargs={"board_id": board.pk})

    def test_requires_authentication(self, api_client, board):
        response = api_client.get(self.export_url(board))

        assert response.status_code == 401

    def test_owner_downloads_default_sprint_range(self, authenticated_client, board):
        board.name = "Backend Project"
        board.current_sprint_number = 2
        board.save(update_fields=["name", "current_sprint_number"])
        board_list = BoardList.objects.create(board=board, name="Todo")
        Card.objects.create(
            board=board, board_list=board_list, created_by_user=board.owner,
            card_number=1, title="First sprint card", sprint_number=1,
        )

        response = authenticated_client.get(self.export_url(board))

        assert response.status_code == 200
        assert response["Content-Type"].startswith("application/json")
        assert 'attachment; filename="backend-project.json"' == response["Content-Disposition"]
        data = json.loads(response.content)
        assert data["sprint_range"] == {"start": 1, "end": 2}
        assert data["sprints"][0]["lists"][0]["cards"][0]["title"] == "First sprint card"

    @pytest.mark.parametrize(
        "params",
        [
            {"start_sprint": "1"},
            {"start_sprint": "0", "end_sprint": "1"},
            {"start_sprint": "2", "end_sprint": "1"},
            {"start_sprint": "1", "end_sprint": "2"},
        ],
    )
    def test_invalid_sprint_range_returns_400(self, authenticated_client, board, params):
        response = authenticated_client.get(self.export_url(board), params)

        assert response.status_code == 400

    def test_outsider_cannot_download_board_export(self, api_client, board):
        outsider = UserFactory()
        api_client.force_authenticate(user=outsider)

        response = api_client.get(self.export_url(board))

        assert response.status_code == 403

    def test_missing_board_returns_404(self, authenticated_client):
        response = authenticated_client.get(
            reverse("boards:board-export-json", kwargs={"board_id": 999999})
        )

        assert response.status_code == 404

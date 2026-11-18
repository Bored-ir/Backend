
from datetime import timezone as datetime_timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, NotFound

from boards.models import (
    Board,
    BoardActivity,
    BoardMember,
    CardActivity,
    Workspace,
)
from boards.services.activity_service import ActivityService
from boards.services.board_dashboard_service import BoardDashboardService
from boards.services.board_list_service import BoardListService
from boards.services.board_service import BoardService
from boards.services.board_workspace_sidebar_service import (
    BoardWorkspaceSidebarService,
)
from boards.services.notification_service import (
    get_card_reminder_days,
    notify_user,
)
from boards.services.recent_service import RecentService
from boards.services.workspace_service import WorkspaceService

from boards.tests.factories import (
    UserFactory,
    WorkspaceFactory,
    BoardFactory,
    BoardMemberFactory,
)


pytestmark = pytest.mark.django_db


# =========================================================
# SHARED FIXTURES
# =========================================================

@pytest.fixture
def users():
    return {
        "owner": UserFactory(phone_number="09120000001"),
        "admin": UserFactory(phone_number="09120000002"),
        "observer": UserFactory(phone_number="09120000003"),
        "outsider": UserFactory(phone_number="09120000004"),
    }


@pytest.fixture
def workspace(users):
    return WorkspaceFactory(
        owner=users["owner"],
        name="Development Workspace",
    )


@pytest.fixture
def board(users, workspace):
    return BoardFactory(
        owner=users["owner"],
        workspace=workspace,
        name="Backend Project",
        description="Backend development project",
    )


# =========================================================
# ACTIVITY SERVICE
# =========================================================

class TestActivityService:

    @patch("boards.services.activity_service.BoardActivity.objects.create")
    def test_log_board_creates_activity(self, mock_create, board, users):
        ActivityService.log_board(
            board=board,
            actor=users["owner"],
            action="board.created",
            description="Created board",
            field_name="name",
            old_value=None,
            new_value="Backend Project",
        )

        mock_create.assert_called_once_with(
            board=board,
            actor=users["owner"],
            action="board.created",
            description="Created board",
            field_name="name",
            old_value="",
            new_value="Backend Project",
        )

    @patch("boards.services.activity_service.CardActivity.objects.create")
    def test_log_card_converts_values_to_strings(
        self,
        mock_create,
        users,
    ):
        card = SimpleNamespace()

        ActivityService.log_card(
            card=card,
            actor=users["owner"],
            action="card.updated.priority",
            description="Changed priority",
            old_value=1,
            new_value=2,
        )

        mock_create.assert_called_once_with(
            card=card,
            actor=users["owner"],
            action="card.updated.priority",
            description="Changed priority",
            field_name="",
            old_value="1",
            new_value="2",
        )

    @patch.object(ActivityService, "log_card")
    @patch.object(ActivityService, "log_board")
    def test_log_card_event_creates_both_activities(
        self,
        mock_log_board,
        mock_log_card,
        users,
        board,
    ):
        card = SimpleNamespace(
            board=board,
            title="Test card",
        )

        ActivityService.log_card_event(
            card=card,
            actor=users["owner"],
            action="card.created",
            description="Created card",
            old_value=None,
            new_value="Test card",
        )

        mock_log_board.assert_called_once()
        mock_log_card.assert_called_once()

        assert mock_log_board.call_args.kwargs["board"] == board
        assert mock_log_card.call_args.kwargs["card"] == card

    @patch.object(ActivityService, "log_card_event")
    def test_log_card_update_logs_only_changed_fields(
        self,
        mock_log_event,
        users,
        board,
    ):
        card = SimpleNamespace(
            board=board,
            title="Updated title",
        )

        ActivityService.log_card_update(
            card=card,
            actor=users["owner"],
            old_values={
                "title": "Old title",
                "description": "Same description",
                "position": 1,
            },
            new_values={
                "title": "Updated title",
                "description": "Same description",
                "position": 2,
            },
        )

        mock_log_event.assert_called_once()

        kwargs = mock_log_event.call_args.kwargs

        assert kwargs["field_name"] == "title"
        assert kwargs["old_value"] == "Old title"
        assert kwargs["new_value"] == "Updated title"
        assert kwargs["action"] == "card.updated.title"

    @patch.object(ActivityService, "log_card_event")
    def test_log_card_update_uses_moved_action_for_board_list(
        self,
        mock_log_event,
        users,
        board,
    ):
        card = SimpleNamespace(
            board=board,
            title="Test card",
        )

        ActivityService.log_card_update(
            card=card,
            actor=users["owner"],
            old_values={"board_list": "TODO"},
            new_values={"board_list": "DONE"},
        )

        kwargs = mock_log_event.call_args.kwargs

        assert kwargs["action"] == "card.moved"
        assert kwargs["field_name"] == "board_list"
        assert "TODO" in kwargs["description"]
        assert "DONE" in kwargs["description"]


# =========================================================
# BOARD DASHBOARD SERVICE
# =========================================================

class TestBoardDashboardService:

    def test_owner_can_see_owned_boards(self, users, workspace):
        board = BoardFactory(
            owner=users["owner"],
            workspace=workspace,
        )

        result = BoardDashboardService.get_dashboard(
            user=users["owner"],
        )

        assert result["total_board_count"] == 1
        assert result["workspaces"][0]["boards"][0].id == board.id

    def test_member_can_see_joined_boards(self, users, board):
        BoardMemberFactory(
            board=board,
            user=users["admin"],
            role=BoardMember.Role.ADMIN,
        )

        result = BoardDashboardService.get_dashboard(
            user=users["admin"],
        )

        assert result["total_board_count"] == 1
        assert result["workspaces"][0]["boards"][0].id == board.id

    def test_user_without_boards_gets_empty_result(self, users):
        result = BoardDashboardService.get_dashboard(
            user=users["outsider"],
        )

        assert result["total_board_count"] == 0
        assert result["workspaces"] == []

    def test_manageable_filter_includes_owned_boards(self, users, board):
        result = BoardDashboardService.get_dashboard(
            user=users["owner"],
            access="manageable",
        )

        assert result["total_board_count"] == 1
        assert result["workspaces"][0]["boards"][0].id == board.id

    def test_manageable_filter_includes_admin_memberships(
        self,
        users,
        board,
    ):
        BoardMemberFactory(
            board=board,
            user=users["admin"],
            role=BoardMember.Role.ADMIN,
        )

        result = BoardDashboardService.get_dashboard(
            user=users["admin"],
            access="manageable",
        )

        assert result["total_board_count"] == 1

    def test_manageable_filter_excludes_observers(self, users, board):
        BoardMemberFactory(
            board=board,
            user=users["observer"],
            role=BoardMember.Role.OBSERVER,
        )

        result = BoardDashboardService.get_dashboard(
            user=users["observer"],
            access="manageable",
        )

        assert result["total_board_count"] == 0

    def test_search_filters_by_board_name(self, users, workspace):
        BoardFactory(
            owner=users["owner"],
            workspace=workspace,
            name="Backend Development",
        )
        BoardFactory(
            owner=users["owner"],
            workspace=workspace,
            name="Mobile Development",
        )

        result = BoardDashboardService.get_dashboard(
            user=users["owner"],
            search="Backend",
        )

        assert result["total_board_count"] == 1
        assert (
            result["workspaces"][0]["boards"][0].name
            == "Backend Development"
        )

    def test_search_filters_by_workspace_name(self, users, workspace):
        second_workspace = WorkspaceFactory(
            owner=users["owner"],
            name="Marketing Workspace",
        )

        BoardFactory(
            owner=users["owner"],
            workspace=workspace,
        )
        BoardFactory(
            owner=users["owner"],
            workspace=second_workspace,
        )

        result = BoardDashboardService.get_dashboard(
            user=users["owner"],
            search="Marketing",
        )

        assert result["total_board_count"] == 1
        assert (
            result["workspaces"][0]["workspace_name"]
            == "Marketing Workspace"
        )

    def test_search_filters_by_description(self, users, workspace):
        BoardFactory(
            owner=users["owner"],
            workspace=workspace,
            description="Django backend development",
        )

        result = BoardDashboardService.get_dashboard(
            user=users["owner"],
            search="Django",
        )

        assert result["total_board_count"] == 1

    def test_search_ignores_surrounding_whitespace(
        self,
        users,
        workspace,
    ):
        BoardFactory(
            owner=users["owner"],
            workspace=workspace,
            name="Backend Development",
        )

        result = BoardDashboardService.get_dashboard(
            user=users["owner"],
            search="  Backend  ",
        )

        assert result["total_board_count"] == 1


# =========================================================
# BOARD SERVICE
# =========================================================

class TestBoardService:

    def test_get_boards_returns_only_owned_boards(
        self,
        users,
        workspace,
        board,
    ):
        other_workspace = WorkspaceFactory(
            owner=users["admin"],
        )

        BoardFactory(
            owner=users["admin"],
            workspace=other_workspace,
        )

        result = list(BoardService.get_boards(users["owner"]))

        assert len(result) == 1
        assert result[0].id == board.id

    def test_get_board_returns_owned_board(self, users, board):
        result = BoardService.get_board(
            user=users["owner"],
            board_id=board.id,
        )

        assert result.id == board.id

    def test_get_board_rejects_another_users_board(self, users, board):
        with pytest.raises(Board.DoesNotExist):
            BoardService.get_board(
                user=users["outsider"],
                board_id=board.id,
            )

    def test_get_accessible_board_allows_member(self, users, board):
        BoardMemberFactory(
            board=board,
            user=users["observer"],
            role=BoardMember.Role.OBSERVER,
        )

        result = BoardService.get_accessible_board(
            user=users["observer"],
            board_id=board.id,
        )

        assert result.id == board.id

    def test_get_accessible_board_rejects_outsider(self, users, board):
        with pytest.raises(PermissionDenied):
            BoardService.get_accessible_board(
                user=users["outsider"],
                board_id=board.id,
            )

    def test_get_editable_board_allows_admin(self, users, board):
        BoardMemberFactory(
            board=board,
            user=users["admin"],
            role=BoardMember.Role.ADMIN,
        )

        result = BoardService.get_editable_board(
            user=users["admin"],
            board_id=board.id,
        )

        assert result.id == board.id

    def test_get_editable_board_rejects_observer(self, users, board):
        BoardMemberFactory(
            board=board,
            user=users["observer"],
            role=BoardMember.Role.OBSERVER,
        )

        with pytest.raises(
            PermissionDenied,
            match="Board members cannot edit board settings",
        ):
            BoardService.get_editable_board(
                user=users["observer"],
                board_id=board.id,
            )

    @patch("boards.services.board_service.ActivityService.log_board")
    def test_update_board_changes_name(
        self,
        mock_log,
        users,
        board,
    ):
        result = BoardService.update_board(
            user=users["owner"],
            board_id=board.id,
            validated_data={"name": "Updated Project"},
        )

        board.refresh_from_db()

        assert result.name == "Updated Project"
        assert board.name == "Updated Project"
        mock_log.assert_called_once()

    def test_update_board_rejects_unsupported_fields(
        self,
        users,
        board,
    ):
        with pytest.raises(
            ValueError,
            match="cannot be updated",
        ):
            BoardService.update_board(
                user=users["owner"],
                board_id=board.id,
                validated_data={"owner": users["admin"]},
            )

    def test_update_board_rejects_observer(self, users, board):
        BoardMemberFactory(
            board=board,
            user=users["observer"],
            role=BoardMember.Role.OBSERVER,
        )

        with pytest.raises(PermissionDenied):
            BoardService.update_board(
                user=users["observer"],
                board_id=board.id,
                validated_data={"name": "Unauthorized"},
            )


# =========================================================
# BOARD WORKSPACE SIDEBAR SERVICE
# =========================================================

class TestBoardWorkspaceSidebarService:

    def test_workspace_owner_can_see_all_boards(
        self,
        users,
        workspace,
    ):
        first_board = BoardFactory(
            owner=users["owner"],
            workspace=workspace,
        )

        second_board = BoardFactory(
            owner=users["admin"],
            workspace=workspace,
        )

        result = list(
            BoardWorkspaceSidebarService.get_workspace_boards(
                user=users["owner"],
                workspace_id=workspace.id,
            )
        )

        returned_ids = {item.id for item in result}

        assert returned_ids == {
            first_board.id,
            second_board.id,
        }

    def test_member_can_see_accessible_board(self, users, board):
        BoardMemberFactory(
            board=board,
            user=users["observer"],
            role=BoardMember.Role.OBSERVER,
        )

        result = list(
            BoardWorkspaceSidebarService.get_workspace_boards(
                user=users["observer"],
                workspace_id=board.workspace_id,
            )
        )

        assert len(result) == 1
        assert result[0].id == board.id

    def test_user_without_access_gets_workspace_does_not_exist(
        self,
        users,
        workspace,
    ):
        BoardFactory(
            owner=users["owner"],
            workspace=workspace,
        )

        with pytest.raises(Workspace.DoesNotExist):
            BoardWorkspaceSidebarService.get_workspace_boards(
                user=users["outsider"],
                workspace_id=workspace.id,
            )

    def test_missing_workspace_raises_does_not_exist(self, users):
        with pytest.raises(Workspace.DoesNotExist):
            BoardWorkspaceSidebarService.get_workspace_boards(
                user=users["owner"],
                workspace_id=999999,
            )


# =========================================================
# WORKSPACE SERVICE
# =========================================================

class TestWorkspaceService:

    def test_owner_can_see_workspace_without_boards(
        self,
        users,
        workspace,
    ):
        result = WorkspaceService.get_workspaces(users["owner"])

        assert workspace.id in [item.id for item in result]

    def test_workspace_visible_through_owned_board(
        self,
        users,
        workspace,
    ):
        BoardFactory(
            owner=users["admin"],
            workspace=workspace,
        )

        result = WorkspaceService.get_workspaces(users["admin"])

        assert workspace.id in [item.id for item in result]

    def test_workspace_visible_through_membership(
        self,
        users,
        board,
    ):
        BoardMemberFactory(
            board=board,
            user=users["observer"],
            role=BoardMember.Role.OBSERVER,
        )

        result = WorkspaceService.get_workspaces(users["observer"])

        assert board.workspace_id in [item.id for item in result]

    def test_user_cannot_see_unrelated_workspace(
        self,
        users,
        workspace,
    ):
        result = WorkspaceService.get_workspaces(users["outsider"])

        assert workspace.id not in [item.id for item in result]

    def test_search_filters_workspace_name(self, users, workspace):
        WorkspaceFactory(
            owner=users["owner"],
            name="Marketing Workspace",
        )

        result = WorkspaceService.get_workspaces(
            user=users["owner"],
            search="Marketing",
        )

        assert len(result) == 1
        assert result[0].name == "Marketing Workspace"

    def test_search_ignores_surrounding_whitespace(
        self,
        users,
        workspace,
    ):
        result = WorkspaceService.get_workspaces(
            user=users["owner"],
            search="  Development  ",
        )

        assert len(result) == 1
        assert result[0].id == workspace.id

    def test_most_board_sort_orders_by_board_count(
        self,
        users,
    ):
        first_workspace = WorkspaceFactory(
            owner=users["owner"],
            name="First",
        )
        second_workspace = WorkspaceFactory(
            owner=users["owner"],
            name="Second",
        )

        BoardFactory(
            owner=users["owner"],
            workspace=first_workspace,
        )

        BoardFactory(
            owner=users["owner"],
            workspace=second_workspace,
        )
        BoardFactory(
            owner=users["owner"],
            workspace=second_workspace,
        )

        result = list(
            WorkspaceService.get_workspaces(
                user=users["owner"],
                sort="most_board",
            )
        )

        assert result[0].id == second_workspace.id
        assert result[0].board_count == 2


# =========================================================
# NOTIFICATION SERVICE
# =========================================================

class TestNotificationService:

    def test_get_card_reminder_days_returns_saved_preference(self):
        mock_queryset = MagicMock()
        mock_queryset.values_list.return_value.first.return_value = 3

        with patch(
            "boards.services.notification_service."
            "NotificationPreference.objects.filter",
            return_value=mock_queryset,
        ) as mock_filter:
            result = get_card_reminder_days(user_id=10)

        assert result == 3
        mock_filter.assert_called_once_with(user_id=10)

    def test_get_card_reminder_days_defaults_to_one(self):
        mock_queryset = MagicMock()
        mock_queryset.values_list.return_value.first.return_value = None

        with patch(
            "boards.services.notification_service."
            "NotificationPreference.objects.filter",
            return_value=mock_queryset,
        ):
            result = get_card_reminder_days(user_id=10)

        assert result == 1

    @patch("boards.services.notification_service.Notification.objects.create")
    def test_notify_user_creates_notification(
        self,
        mock_create,
        users,
        board,
    ):
        notify_user(
            recipient=users["admin"],
            actor=users["owner"],
            notification_type="card.assigned",
            title="Card assigned",
            message="You were assigned a card",
            board=board,
        )

        mock_create.assert_called_once_with(
            recipient=users["admin"],
            notification_type="card.assigned",
            title="Card assigned",
            message="You were assigned a card",
            actor=users["owner"],
            board=board,
            invitation=None,
            card=None,
        )

    @patch("boards.services.notification_service.Notification.objects.create")
    def test_notify_user_does_not_notify_actor(
        self,
        mock_create,
        users,
    ):
        result = notify_user(
            recipient=users["owner"],
            actor=users["owner"],
            notification_type="test",
            title="Test",
            message="Test message",
        )

        assert result is None
        mock_create.assert_not_called()

    @patch("boards.services.notification_service.Notification.objects.create")
    def test_notify_user_returns_none_for_missing_recipient(
        self,
        mock_create,
    ):
        result = notify_user(
            recipient=None,
            notification_type="test",
            title="Test",
            message="Test message",
        )

        assert result is None
        mock_create.assert_not_called()


# =========================================================
# RECENT SERVICE
# =========================================================

class TestRecentService:

    def test_touch_stores_object_in_redis(self):
        mock_redis = MagicMock()

        with patch.object(
            RecentService,
            "_redis",
            return_value=mock_redis,
        ):
            result = RecentService.touch(
                user_id=10,
                kind="boards",
                object_id=25,
            )

        assert result.tzinfo == datetime_timezone.utc

        mock_redis.zadd.assert_called_once()
        args, kwargs = mock_redis.zadd.call_args

        assert args[0] == "user:10:recent:boards"
        assert "25" in args[1]

        mock_redis.zremrangebyrank.assert_called_once_with(
            "user:10:recent:boards",
            0,
            -RecentService.LIMIT - 1,
        )

    def test_get_returns_empty_list_when_redis_is_empty(self, users):
        mock_redis = MagicMock()
        mock_redis.zrevrange.return_value = []

        with patch.object(
            RecentService,
            "_redis",
            return_value=mock_redis,
        ):
            result = RecentService.get(
                user=users["owner"],
                kind="boards",
            )

        assert result == []

    def test_get_returns_recent_accessible_boards(
        self,
        users,
        board,
    ):
        timestamp = timezone.now().timestamp()

        mock_redis = MagicMock()
        mock_redis.zrevrange.return_value = [
            (str(board.id), timestamp),
        ]

        with patch.object(
            RecentService,
            "_redis",
            return_value=mock_redis,
        ):
            result = RecentService.get(
                user=users["owner"],
                kind="boards",
            )

        assert len(result) == 1
        assert result[0].id == board.id
        assert result[0].visited_at.timestamp() == pytest.approx(
            timestamp,
            abs=0.001,
        )

    def test_get_excludes_boards_user_cannot_access(
        self,
        users,
        board,
    ):
        timestamp = timezone.now().timestamp()

        mock_redis = MagicMock()
        mock_redis.zrevrange.return_value = [
            (str(board.id), timestamp),
        ]

        with patch.object(
            RecentService,
            "_redis",
            return_value=mock_redis,
        ):
            result = RecentService.get(
                user=users["outsider"],
                kind="boards",
            )

        assert result == []

    def test_get_passes_requested_limit_to_redis(self, users):
        mock_redis = MagicMock()
        mock_redis.zrevrange.return_value = []

        with patch.object(
            RecentService,
            "_redis",
            return_value=mock_redis,
        ):
            RecentService.get(
                user=users["owner"],
                kind="boards",
                limit=5,
            )

        mock_redis.zrevrange.assert_called_once_with(
            f"user:{users['owner'].pk}:recent:boards",
            0,
            4,
            withscores=True,
        )


# =========================================================
# BOARD LIST SERVICE - ACCESS AND PERMISSIONS
# =========================================================

class TestBoardListServiceAccess:

    def test_owner_can_access_board(self, users, board):
        result = BoardListService._get_accessible_board(
            user=users["owner"],
            board_id=board.id,
        )

        assert result.id == board.id

    def test_member_can_access_board(self, users, board):
        BoardMemberFactory(
            board=board,
            user=users["observer"],
            role=BoardMember.Role.OBSERVER,
        )

        result = BoardListService._get_accessible_board(
            user=users["observer"],
            board_id=board.id,
        )

        assert result.id == board.id

    def test_missing_board_raises_not_found(self, users):
        with pytest.raises(NotFound):
            BoardListService._get_accessible_board(
                user=users["owner"],
                board_id=999999,
            )

    def test_outsider_cannot_access_board(self, users, board):
        with pytest.raises(PermissionDenied):
            BoardListService._get_accessible_board(
                user=users["outsider"],
                board_id=board.id,
            )

    def test_owner_can_manage_board(self, users, board):
        result = BoardListService._ensure_can_manage_board(
            user=users["owner"],
            board=board,
        )

        assert result is None

    def test_admin_can_manage_board(self, users, board):
        BoardMemberFactory(
            board=board,
            user=users["admin"],
            role=BoardMember.Role.ADMIN,
        )

        result = BoardListService._ensure_can_manage_board(
            user=users["admin"],
            board=board,
        )

        assert result is None

    def test_observer_cannot_manage_board(self, users, board):
        BoardMemberFactory(
            board=board,
            user=users["observer"],
            role=BoardMember.Role.OBSERVER,
        )

        with pytest.raises(
            PermissionDenied,
            match="You do not have permission to manage this board",
        ):
            BoardListService._ensure_can_manage_board(
                user=users["observer"],
                board=board,
            )

    def test_outsider_cannot_manage_board(self, users, board):
        with pytest.raises(PermissionDenied):
            BoardListService._ensure_can_manage_board(
                user=users["outsider"],
                board=board,
            )

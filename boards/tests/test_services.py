
from datetime import timedelta, timezone as datetime_timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from django.utils import timezone
from django.test import override_settings
from rest_framework.exceptions import PermissionDenied, NotFound, ValidationError

from boards.models import (
    Board,
    BoardActivity,
    BoardList,
    BoardMember,
    Card,
    CardEmbedding,
    CardLabel,
    CardActivity,
    Workspace,
)
from boards.services.activity_service import ActivityService, activity_description, activity_details
from boards.services.board_dashboard_service import BoardDashboardService
from boards.services.board_export_service import build_board_export, encode_board_export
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
from boards.services.semantic_search_service import (
    SemanticSearchService,
    SemanticSearchUnavailable,
)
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


def create_board_card(board, board_list, user, card_number, **fields):
    return Card.objects.create(
        board=board,
        board_list=board_list,
        created_by_user=user,
        card_number=card_number,
        title=fields.pop("title", f"Card {card_number}"),
        **fields,
    )


# =========================================================
# ACTIVITY SERVICE
# =========================================================

class TestActivityService:

    @pytest.mark.parametrize("action,old,new,title,expected", [
        ("board.updated.name", "Old", "New", None, "Changed the name of the board from 'Old' to 'New'."),
        ("board.updated.category", "Work", "Personal", None, "Changed the category of the board from 'Work' to 'Personal'."),
        ("board.updated.sprint_duration_days", 7, 14, None, "Changed the sprint duration of the board from '7' to '14'."),
        ("board.updated.sprint_started_at", "2026-01-01", "2026-01-02", None, "Changed the sprint start date of the board from '2026-01-01' to '2026-01-02'."),
        ("board.updated.current_sprint_number", 1, 2, None, "Changed the current sprint of the board from '1' to '2'."),
        ("list.created", "", "Todo", None, "Created list 'Todo'."),
        ("list.updated.name", "Todo", "Done", None, "Renamed list from 'Todo' to 'Done'."),
        ("list.deleted", "Todo", "", None, "Deleted list 'Todo'."),
        ("board.label.created", "", "Bug", None, "Created label 'Bug'."),
        ("board.label.updated", "Bug", "Feature", None, "Renamed label from 'Bug' to 'Feature'."),
        ("board.label.deleted", "Bug", "", None, "Deleted label 'Bug'."),
        ("card.moved", "Todo", "Done", "Fix login", "Moved card 'Fix login' from list 'Todo' to 'Done'."),
        ("card.updated.story_point", 2, 5, "Fix login", "Changed the story points of card 'Fix login' from '2' to '5'."),
        ("card.updated.sprint_number", 1, 2, "Fix login", "Changed the sprint of card 'Fix login' from '1' to '2'."),
        ("card.updated.due_date", None, "2026-12-18", "Fix login", "Changed the due date of card 'Fix login' from 'not set' to '2026-12-18'."),
        ("card.updated.is_completed", False, True, "Fix login", "Completed card 'Fix login'."),
        ("card.updated.is_completed", True, False, "Fix login", "Reopened card 'Fix login'."),
        ("card.updated.is_archived", False, True, "Fix login", "Archived card 'Fix login'."),
        ("card.updated.is_archived", True, False, "Fix login", "Restored card 'Fix login'."),
        ("card.checklist.item.updated.content", "Before", "After", "Fix login", "Changed a checklist item on card 'Fix login' from 'Before' to 'After'."),
    ])
    def test_approved_event_descriptions(self, action, old, new, title, expected):
        details = activity_details(action, old, new, title)
        assert activity_description(action, details=details) == expected

    def test_private_comment_and_descriptions_are_not_stored(self, board, users):
        board_list = BoardList.objects.create(board=board, name="Todo")
        card = create_board_card(board, board_list, users["owner"], 1)
        ActivityService.log_card_event(card, users["owner"], "card.comment.updated", "ignored",
                                       old_value="private old comment", new_value="private new comment")
        activity = BoardActivity.objects.get(board=board)
        assert activity.details == {"card_title": card.title}
        assert "private" not in activity.description

    def test_history_survives_card_and_board_deletion(self, board, users):
        board_list = BoardList.objects.create(board=board, name="Todo")
        card = create_board_card(board, board_list, users["owner"], 1)
        card_id, board_id = card.pk, board.pk
        ActivityService.log_card_event(card, users["owner"], "card.created", "ignored", new_value="secret")
        board_activity = BoardActivity.objects.get(board=board)
        card_activity = CardActivity.objects.get(card=card)
        assert board_activity.target_type == "card" and board_activity.target_id == card_id
        assert board_activity.new_value == card_activity.new_value == ""
        card.delete()
        card_activity.refresh_from_db()
        assert card_activity.card_id is None and card_activity.card_identifier == card_id
        board.delete()
        board_activity.refresh_from_db()
        assert board_activity.board_id is None and board_activity.board_identifier == board_id

    def test_card_event_rolls_back_if_second_record_fails(self, board, users):
        board_list = BoardList.objects.create(board=board, name="Todo")
        card = create_board_card(board, board_list, users["owner"], 1)
        with patch.object(ActivityService, "log_card", side_effect=RuntimeError("failure")):
            with pytest.raises(RuntimeError):
                ActivityService.log_card_event(card, users["owner"], "card.created", "ignored")
        assert not BoardActivity.objects.filter(board=board).exists()

    @patch("boards.services.activity_service.BoardActivity.objects.create")
    def test_log_board_creates_activity(self, mock_create, board, users):
        ActivityService.log_board(
            board=board,
            actor=users["owner"],
            action="board.created",
            description="Created the board.",
            field_name="name",
            old_value=None,
            new_value="Backend Project",
        )

        mock_create.assert_called_once_with(
            board=board,
            actor=users["owner"],
            action="board.created",
            description="Created the board.",
            field_name="name",
            old_value="",
            new_value="",
            board_identifier=board.pk,
            target_type="",
            target_id=None,
            details={},
        )

    @patch("boards.services.activity_service.CardActivity.objects.create")
    def test_log_card_converts_values_to_strings(
        self,
        mock_create,
        users,
    ):
        card = SimpleNamespace(pk=1)

        ActivityService.log_card(
            card=card,
            actor=users["owner"],
            action="card.updated.priority",
            description="Changed the priority of the card from '1' to '2'.",
            old_value=1,
            new_value=2,
        )

        mock_create.assert_called_once_with(
            card=card,
            actor=users["owner"],
            action="card.updated.priority",
            description="Changed the priority of the card from '1' to '2'.",
            field_name="",
            old_value="",
            new_value="",
            card_identifier=1,
            details={"old_value": 1, "new_value": 2},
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
            pk=1,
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
        assert kwargs["description"] == "Moved a card to another list."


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


# =========================================================
# BOARD LIST SERVICE OPERATIONS
# =========================================================

class TestBoardListServiceOperations:

    def test_get_board_lists_applies_search_priority_label_and_story_point_filters(
        self, users, board
    ):
        board_list = BoardList.objects.create(board=board, name="Todo", position=0)
        empty_list = BoardList.objects.create(board=board, name="Empty", position=1)
        label = CardLabel.objects.create(board=board, name="Backend")
        matching = create_board_card(
            board, board_list, users["owner"], 1,
            title="API work", description="Authentication endpoint",
            priority=Card.Priority.HIGH, story_point=5,
        )
        matching.labels.add(label)
        create_board_card(
            board, board_list, users["owner"], 2,
            title="UI work", priority=Card.Priority.LOW, story_point=3,
        )
        archived = create_board_card(
            board, board_list, users["owner"], 3,
            title="Archived API", priority=Card.Priority.HIGH,
            story_point=5, is_archived=True,
        )
        BoardList.objects.create(board=board, name="Archived", is_archived=True)

        result = BoardListService.get_board_lists(
            user=users["owner"],
            board_id=board.pk,
            filters={
                "search": "authentication",
                "priority": Card.Priority.HIGH,
                "label": "Backend",
                "story_point": 5,
            },
        )

        lists = list(result["lists"])
        assert [item.name for item in lists] == ["Todo", "Empty"]
        assert [card.pk for card in lists[0].api_cards] == [matching.pk]
        assert lists[1].api_cards == []
        assert archived.pk not in [card.pk for card in lists[0].api_cards]

    def test_get_filter_options_uses_active_cards_and_board_labels(self, users, board):
        board.category = "Engineering"
        board.save(update_fields=["category"])
        board_list = BoardList.objects.create(board=board, name="Todo")
        label = CardLabel.objects.create(board=board, name="Backend")
        card = create_board_card(
            board, board_list, users["owner"], 1,
            priority=Card.Priority.HIGH, story_point=8,
        )
        card.labels.add(label)
        archived_list = BoardList.objects.create(board=board, name="Archived", is_archived=True)
        create_board_card(
            board, archived_list, users["owner"], 2,
            priority=Card.Priority.LOW, story_point=13,
        )

        result = BoardListService.get_filter_options(users["owner"], board.pk)

        assert result["board_category"] == "Engineering"
        assert result["priorities"] == [{"value": "high", "label": "High"}]
        assert result["labels"] == ["Backend"]
        assert result["story_points"] == [8]

    def test_get_board_status_calculates_progress_and_over_capacity(
        self, users, board
    ):
        now = timezone.now()
        board.sprint_duration_days = 14
        board.sprint_capacity = 1
        board.sprint_started_at = now - timedelta(days=15)
        board.save(update_fields=["sprint_duration_days", "sprint_capacity", "sprint_started_at"])
        board_list = BoardList.objects.create(board=board, name="Todo")
        create_board_card(
            board, board_list, users["owner"], 1,
            sprint_number=2, is_completed=True,
        )
        create_board_card(board, board_list, users["owner"], 2, sprint_number=2)

        with patch("boards.services.board_list_service.timezone.now", return_value=now):
            result = BoardListService.get_board_status(users["owner"], board.pk)

        assert result["sprint_number"] == 2
        assert result["sprint_number_source"] == "calculated"
        assert result["selected_sprint_is_current"] is True
        assert result["sprint_progress"] == {
            "total_cards": 2, "completed_cards": 1, "percentage": 50.0,
        }
        assert result["capacity"] == {
            "capacity": 1,
            "cards_in_sprint": 2,
            "remaining_capacity": 0,
            "over_capacity_by": 1,
            "percentage": 200.0,
        }

    def test_get_board_status_supports_future_sprint_and_unlimited_capacity(
        self, users, board
    ):
        now = timezone.now()
        board.sprint_duration_days = 14
        board.sprint_capacity = None
        board.sprint_started_at = now
        board.save(update_fields=["sprint_duration_days", "sprint_capacity", "sprint_started_at"])

        with patch("boards.services.board_list_service.timezone.now", return_value=now):
            result = BoardListService.get_board_status(users["owner"], board.pk, sprint_number=2)

        assert result["sprint_number_source"] == "query"
        assert result["is_sprint_started"] is False
        assert result["sprint_day"] == 0
        assert result["elapsed_percentage"] == 0.0
        assert result["capacity"]["remaining_capacity"] is None
        assert result["capacity"]["percentage"] is None

    def test_create_board_list_creates_activity(self, users, board):
        result = BoardListService.create_board_list(
            users["owner"], board.pk, {"name": "Ready", "position": 0}
        )

        assert result.name == "Ready"
        assert result.api_cards == []
        assert BoardActivity.objects.filter(
            board=board, action="list.created", actor=users["owner"]
        ).exists()

    def test_observer_cannot_create_board_list(self, users, board):
        BoardMemberFactory(board=board, user=users["observer"])

        with pytest.raises(PermissionDenied):
            BoardListService.create_board_list(
                users["observer"], board.pk, {"name": "Blocked"}
            )

    def test_update_board_list_renames_and_reorders_lists(self, users, board):
        first = BoardList.objects.create(board=board, name="First", position=0)
        second = BoardList.objects.create(board=board, name="Second", position=1)
        third = BoardList.objects.create(board=board, name="Third", position=2)

        result = BoardListService.update_board_list(
            users["owner"], board.pk, first.pk, {"name": "Renamed", "position": 2}
        )

        assert result.name == "Renamed"
        assert list(
            BoardList.objects.filter(board=board, is_archived=False)
            .order_by("position").values_list("name", flat=True)
        ) == ["Second", "Third", "Renamed"]
        assert BoardActivity.objects.filter(board=board, action="list.updated.name").exists()

    @pytest.mark.parametrize(
        "payload",
        [{}, {"color": "#ffffff"}, {"position": 1}],
    )
    def test_update_board_list_rejects_empty_unsupported_or_out_of_range_data(
        self, users, board, payload
    ):
        board_list = BoardList.objects.create(board=board, name="Only", position=0)

        with pytest.raises(ValidationError):
            BoardListService.update_board_list(
                users["owner"], board.pk, board_list.pk, payload
            )

    def test_delete_board_list_deletes_its_cards_and_records_activity(
        self, users, board
    ):
        board_list = BoardList.objects.create(board=board, name="Remove me")
        card = create_board_card(board, board_list, users["owner"], 1)

        BoardListService.delete_board_list(users["owner"], board.pk, board_list.pk)

        assert not BoardList.objects.filter(pk=board_list.pk).exists()
        assert not Card.objects.filter(pk=card.pk).exists()
        assert BoardActivity.objects.filter(board=board, action="list.deleted").exists()


# =========================================================
# SEMANTIC SEARCH SERVICE
# =========================================================

class TestSemanticSearchService:

    @pytest.mark.parametrize(
        ("vector", "expected"),
        [([1, 2.5], [1.0, 2.5]), (("3", 4), [3.0, 4.0]), ([], None), (["x"], None), ([float("inf")], None)],
    )
    def test_normalize_vector_accepts_only_finite_numeric_values(self, vector, expected):
        assert SemanticSearchService._normalize_vector(vector) == expected

    def test_cosine_similarity_handles_valid_zero_and_mismatched_vectors(self):
        assert SemanticSearchService._cosine_similarity([1, 0], [0, 1]) == 0
        assert SemanticSearchService._cosine_similarity([1, 0], [-1, 0]) == -1
        assert SemanticSearchService._cosine_similarity([0, 0], [1, 0]) is None
        assert SemanticSearchService._cosine_similarity([1], [1, 0]) is None

    @pytest.mark.parametrize("value", ["bad", 0, 1.1, float("nan")])
    def test_invalid_result_percentage_falls_back_to_default(self, settings, value):
        settings.SEMANTIC_SEARCH_RESULT_PERCENTAGE = value

        assert SemanticSearchService._get_result_percentage() == 0.5

    @pytest.mark.parametrize("value", ["bad", -1.1, 1.1, float("nan")])
    def test_invalid_minimum_similarity_falls_back_to_default(self, settings, value):
        settings.SEMANTIC_SEARCH_MIN_SIMILARITY = value

        assert SemanticSearchService._get_min_similarity() == 0.0

    def test_missing_embedding_model_is_reported_as_service_unavailable(self, settings):
        settings.AI_EMBEDDING_MODEL = ""

        with pytest.raises(SemanticSearchUnavailable):
            SemanticSearchService._get_embedding_model()

    def test_search_rejects_missing_board_query_and_invalid_similarity(self):
        with pytest.raises(ValueError, match="board_id"):
            SemanticSearchService.search_cards(None, "query")
        with pytest.raises(ValueError, match="non-empty"):
            SemanticSearchService.search_cards(1, "  ")
        with pytest.raises(ValueError, match="min_similarity"):
            SemanticSearchService.search_cards(1, "query", min_similarity=2)

    def test_search_translates_embedding_provider_failure(self):
        with patch(
            "boards.services.semantic_search_service.generate_embedding",
            side_effect=RuntimeError("provider down"),
        ), override_settings(AI_EMBEDDING_MODEL="test-model"):
            with pytest.raises(SemanticSearchUnavailable):
                SemanticSearchService._generate_query_embedding("query")

    def test_search_returns_cards_ranked_by_cosine_similarity(self, users, board):
        board_list = BoardList.objects.create(board=board, name="Todo")
        best = create_board_card(
            board, board_list, users["owner"], 1, title="Best"
        )
        other = create_board_card(
            board, board_list, users["owner"], 2, title="Other"
        )
        CardEmbedding.objects.create(
            card=best, embedding=[1, 0], model_name="test-model", source_title=best.title
        )
        CardEmbedding.objects.create(
            card=other, embedding=[0, 1], model_name="test-model", source_title=other.title
        )

        with patch.object(SemanticSearchService, "_generate_query_embedding", return_value=[1, 0]), \
             patch.object(SemanticSearchService, "_get_result_percentage", return_value=1.0), \
             patch.object(SemanticSearchService, "_get_embedding_model", return_value="test-model"):
            results = SemanticSearchService.search_cards(board.pk, " query ")

        assert [card.pk for card in results] == [best.pk, other.pk]

    def test_search_skips_corrupt_and_incompatible_stored_vectors(self, users, board):
        board_list = BoardList.objects.create(board=board, name="Todo")
        card = create_board_card(
            board, board_list, users["owner"], 1
        )
        CardEmbedding.objects.create(
            card=card, embedding=[1, 2, 3], model_name="test-model", source_title=card.title
        )

        with patch.object(SemanticSearchService, "_generate_query_embedding", return_value=[1, 0]), \
             patch.object(SemanticSearchService, "_get_result_percentage", return_value=1.0), \
             patch.object(SemanticSearchService, "_get_embedding_model", return_value="test-model"):
            assert SemanticSearchService.search_cards(board.pk, "query") == []


# =========================================================
# BOARD EXPORT SERVICE
# =========================================================

class TestBoardExportService:

    def test_export_groups_sprint_cards_and_unassigned_cards(self, users, board):
        board.current_sprint_number = 2
        board.save(update_fields=["current_sprint_number"])
        board_list = BoardList.objects.create(board=board, name="Todo", position=0)
        sprint_one = create_board_card(
            board, board_list, users["owner"], 1, sprint_number=1
        )
        sprint_three = create_board_card(
            board, board_list, users["owner"], 2, sprint_number=3
        )
        unassigned = create_board_card(
            board, board_list, users["owner"], 3, sprint_number=None
        )

        result = build_board_export(board, 1, 2)

        assert result["format_version"] == 1
        assert result["sprint_range"] == {"start": 1, "end": 2}
        assert [item["number"] for item in result["sprints"]] == [1, 2]
        assert [card["id"] for card in result["sprints"][0]["lists"][0]["cards"]] == [sprint_one.pk]
        assert result["sprints"][1]["lists"][0]["cards"] == []
        assert [card["id"] for card in result["unassigned_cards"][0]["cards"]] == [unassigned.pk]
        assert sprint_three.pk not in {
            card["id"]
            for sprint in result["sprints"]
            for item in sprint["lists"]
            for card in item["cards"]
        }

    def test_export_includes_card_metadata_and_only_active_comments(self, users, board):
        from boards.models import Comment

        board_list = BoardList.objects.create(board=board, name="Todo")
        card = create_board_card(
            board, board_list, users["owner"], 1, sprint_number=1,
            description="Card description",
        )
        card.assignees.add(users["observer"])
        Comment.objects.create(card=card, user=users["owner"], content="Keep this")
        Comment.objects.create(
            card=card, user=users["owner"], content="Deleted",
            deleted_at=timezone.now(),
        )

        result = build_board_export(board, 1, 1)
        card_data = result["sprints"][0]["lists"][0]["cards"][0]

        assert card_data["description"] == "Card description"
        assert card_data["created_by"]["id"] == users["owner"].pk
        assert card_data["assignees"] == [
            {"id": users["observer"].pk, "display_name": users["observer"].display_name}
        ]
        assert [item["content"] for item in card_data["comments"]] == ["Keep this"]

    def test_encode_board_export_serializes_dates_and_unicode(self):
        import json
        from datetime import date

        encoded = encode_board_export({"date": date(2026, 1, 2), "title": "فارسی"})

        assert "فارسی" in encoded
        assert json.loads(encoded) == {"date": "2026-01-02", "title": "فارسی"}

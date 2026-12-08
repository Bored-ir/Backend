from datetime import datetime, timedelta, timezone as datetime_timezone
from types import SimpleNamespace

import pytest
from django.http import Http404
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from boards.models import BoardMember
from boards.tests.factories import BoardMemberFactory, UserFactory
from burndown.models import BurndownSprintAccess
from burndown.services.burndown_service import BurndownService
from burndown.tests.factories import create_burndown_board


pytestmark = pytest.mark.django_db


@pytest.fixture
def burndown_context():
    owner = UserFactory()
    admin = UserFactory()
    member = UserFactory()
    outsider = UserFactory()
    board = create_burndown_board(owner)
    board.sprint_started_at = datetime(2026, 2, 2, 9, tzinfo=datetime_timezone.utc)
    board.sprint_duration_days = 14
    board.save(update_fields=["sprint_started_at", "sprint_duration_days"])
    BoardMemberFactory(board=board, user=admin, role=BoardMember.Role.ADMIN)
    BoardMemberFactory(board=board, user=member)
    return {"owner": owner, "admin": admin, "member": member, "outsider": outsider, "board": board}


class TestBurndownService:

    def test_get_board_context_identifies_owner_as_member_and_admin(self, burndown_context):
        board, member, admin = BurndownService.get_board_context(
            burndown_context["owner"], burndown_context["board"].pk
        )

        assert board == burndown_context["board"]
        assert member is True
        assert admin is True

    def test_get_board_context_identifies_board_admin(self, burndown_context):
        _, member, admin = BurndownService.get_board_context(
            burndown_context["admin"], burndown_context["board"].pk
        )

        assert member is True
        assert admin is True

    def test_get_board_context_identifies_regular_member(self, burndown_context):
        _, member, admin = BurndownService.get_board_context(
            burndown_context["member"], burndown_context["board"].pk
        )

        assert member is True
        assert admin is False

    def test_get_board_context_rejects_missing_board(self, burndown_context):
        with pytest.raises(Http404):
            BurndownService.get_board_context(burndown_context["owner"], 999999)

    def test_get_sprint_period_calculates_sprint_dates_from_sprint_one(self, burndown_context):
        board = burndown_context["board"]

        start, end, start_date, end_date = BurndownService.get_sprint_period(board, 2)

        assert start == board.sprint_started_at + timedelta(days=14)
        assert end == start + timedelta(days=14)
        assert start_date == timezone.localtime(start).date()
        assert end_date == timezone.localtime(end).date() - timedelta(days=1)

    @pytest.mark.parametrize("sprint_number", [0, -1])
    def test_get_sprint_period_rejects_nonpositive_sprint_number(self, burndown_context, sprint_number):
        with pytest.raises(ValidationError):
            BurndownService.get_sprint_period(burndown_context["board"], sprint_number)

    def test_get_sprint_period_rejects_zero_sprint_duration(self):
        board = SimpleNamespace(sprint_duration_days=0, sprint_started_at=timezone.now())

        with pytest.raises(ValidationError):
            BurndownService.get_sprint_period(board, 1)

    def test_get_sprint_period_rejects_missing_sprint_start(self):
        board = SimpleNamespace(sprint_duration_days=14, sprint_started_at=None)

        with pytest.raises(ValidationError):
            BurndownService.get_sprint_period(board, 1)

    @pytest.mark.parametrize(
        ("state", "expected"),
        [(None, "editable"), ("disabled", "disabled"), ("view_only", "view_only"), ("editable", "editable")],
    )
    def test_get_sprint_access_state_uses_configured_state_or_editable_default(
        self, burndown_context, state, expected
    ):
        board = burndown_context["board"]
        if state is not None:
            BurndownSprintAccess.objects.create(
                board=board, sprint_number=3, access_state=state
            )

        assert BurndownService.get_sprint_access_state(board, 3) == expected

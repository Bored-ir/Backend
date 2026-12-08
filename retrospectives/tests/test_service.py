from datetime import date, datetime, timezone as datetime_timezone

import pytest

from boards.tests.factories import BoardMemberFactory, UserFactory
from retrospectives.tests.factories import (
    create_retrospective,
    create_retrospective_board,
)
from retrospectives.services.retrospective_service import RetrospectiveService


pytestmark = pytest.mark.django_db


class TestRetrospectiveService:

    def test_owner_is_board_member_and_admin(self):
        owner = UserFactory(phone_number="09129990001")
        board = create_retrospective_board(owner)

        returned_board, is_member, is_admin = RetrospectiveService.get_board_context(
            owner, board.pk
        )

        assert returned_board == board
        assert is_member is True
        assert is_admin is True

    def test_board_member_is_not_admin_by_default(self):
        owner = UserFactory(phone_number="09129990002")
        member = UserFactory(phone_number="09129990003")
        board = create_retrospective_board(owner)
        BoardMemberFactory(board=board, user=member)

        _, is_member, is_admin = RetrospectiveService.get_board_context(member, board.pk)

        assert is_member is True
        assert is_admin is False

    def test_non_member_is_not_authorized_for_board(self):
        owner = UserFactory(phone_number="09129990004")
        outsider = UserFactory(phone_number="09129990005")
        board = create_retrospective_board(owner)

        _, is_member, is_admin = RetrospectiveService.get_board_context(
            outsider, board.pk
        )

        assert is_member is False
        assert is_admin is False

    def test_admin_can_view_unpublished_retrospective(self):
        owner = UserFactory(phone_number="09129990006")
        board = create_retrospective_board(owner)
        retrospective = create_retrospective(board, owner, is_visible=False)

        assert RetrospectiveService.can_view(retrospective, is_admin=True) is True

    def test_member_cannot_view_unpublished_retrospective(self):
        owner = UserFactory(phone_number="09129990007")
        board = create_retrospective_board(owner)
        retrospective = create_retrospective(board, owner, is_visible=False)

        assert RetrospectiveService.can_view(retrospective, is_admin=False) is False

    def test_member_can_view_published_retrospective(self):
        owner = UserFactory(phone_number="09129990008")
        board = create_retrospective_board(owner)
        retrospective = create_retrospective(board, owner, is_visible=True)

        assert RetrospectiveService.can_view(retrospective, is_admin=False) is True

    def test_sprint_date_uses_board_start_and_duration(self):
        owner = UserFactory(phone_number="09129990009")
        board = create_retrospective_board(owner)
        board.sprint_started_at = datetime(2026, 1, 1, tzinfo=datetime_timezone.utc)
        board.sprint_duration_days = 14

        sprint_date = RetrospectiveService.get_sprint_date(board, sprint_number=3)

        assert sprint_date == date(2026, 1, 29)

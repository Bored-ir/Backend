import csv
from datetime import date, timedelta
from io import StringIO

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from boards.models import BoardMember
from boards.tests.factories import BoardMemberFactory, UserFactory
from burndown.models import BurndownDailyEntry, BurndownSprintAccess
from burndown.services.burndown_service import BurndownService
from burndown.tests.factories import create_burndown_board, create_card


pytestmark = pytest.mark.django_db


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def burndown_context():
    owner = UserFactory()
    admin = UserFactory()
    member = UserFactory()
    outsider = UserFactory()
    board = create_burndown_board(owner)
    board.sprint_started_at = BurndownService.get_sprint_period(board, 1)[0]
    board.sprint_duration_days = 14
    board.current_sprint_number = 2
    board.save(update_fields=["sprint_started_at", "sprint_duration_days", "current_sprint_number"])
    BoardMemberFactory(board=board, user=admin, role=BoardMember.Role.ADMIN)
    BoardMemberFactory(board=board, user=member)
    return {"owner": owner, "admin": admin, "member": member, "outsider": outsider, "board": board}


def authenticate(api_client, user):
    api_client.force_authenticate(user=user)
    return api_client


def board_url(context):
    return reverse("burndown:board-burndown", kwargs={"board_id": context["board"].pk})


def access_url(context):
    return reverse("burndown:board-burndown-access", kwargs={"board_id": context["board"].pk})


def export_url(context):
    return reverse("burndown:board-burndown-export", kwargs={"board_id": context["board"].pk})


def sprint_dates(context, sprint_number=2):
    return BurndownService.get_sprint_period(context["board"], sprint_number)[2:]


class TestBurndownBoardAPI:

    def test_requires_authentication(self, api_client, burndown_context):
        response = api_client.get(board_url(burndown_context))

        assert response.status_code == 401

    def test_nonmember_cannot_view_board_burndown(self, api_client, burndown_context):
        response = authenticate(api_client, burndown_context["outsider"]).get(board_url(burndown_context))

        assert response.status_code == 403

    def test_missing_board_returns_404(self, api_client, burndown_context):
        response = authenticate(api_client, burndown_context["owner"]).get(
            reverse("burndown:board-burndown", kwargs={"board_id": 999999})
        )

        assert response.status_code == 404

    def test_owner_gets_sprint_summary_and_default_access(self, api_client, burndown_context):
        board = burndown_context["board"]
        todo = create_card(board, burndown_context["owner"], sprint_number=2, story_point=5)
        board.next_card_number += 1
        board.save(update_fields=["next_card_number"])
        done = create_card(
            board, burndown_context["owner"], sprint_number=2, story_point=3, is_completed=True
        )

        response = authenticate(api_client, burndown_context["owner"]).get(board_url(burndown_context))

        assert response.status_code == 200
        assert response.data["sprint"]["number"] == 2
        assert response.data["access_state"] == "editable"
        assert response.data["can_edit"] is True
        assert response.data["summary"]["total_cards"] == 2
        assert response.data["summary"]["completed_cards"] == 1
        assert response.data["summary"]["total_story_points"] == 8
        assert response.data["summary"]["completed_story_points"] == 3
        assert response.data["summary"]["remaining_story_points"] == 5
        assert {card["id"] for card in response.data["cards"]} == {todo.id, done.id}

    def test_day_number_is_capped_at_sprint_duration(self, api_client, burndown_context, monkeypatch):
        start_date, _ = sprint_dates(burndown_context)
        monkeypatch.setattr(
            "burndown.views.burndown_views.timezone.localdate",
            lambda: start_date + timedelta(days=20),
        )

        response = authenticate(api_client, burndown_context["owner"]).get(board_url(burndown_context))

        assert response.status_code == 200
        assert response.data["day_number"] == burndown_context["board"].sprint_duration_days

    def test_member_can_view_and_filter_entries(self, api_client, burndown_context):
        start_date, _ = sprint_dates(burndown_context)
        entry = BurndownDailyEntry.objects.create(
            board=burndown_context["board"], sprint_number=2,
            member=burndown_context["member"], report_date=start_date,
            estimated=8, done=2, description="Daily update",
        )

        response = authenticate(api_client, burndown_context["member"]).get(
            board_url(burndown_context), {"member_id": burndown_context["member"].pk}
        )

        assert response.status_code == 200
        assert [row["id"] for row in response.data["entries"]] == [entry.pk]
        assert response.data["entries"][0]["member_name"] == burndown_context["member"].display_name

    def test_date_range_filters_daily_entries_inclusive(self, api_client, burndown_context):
        start_date, _ = sprint_dates(burndown_context)
        first = BurndownDailyEntry.objects.create(
            board=burndown_context["board"], sprint_number=2,
            member=burndown_context["member"], report_date=start_date,
        )
        BurndownDailyEntry.objects.create(
            board=burndown_context["board"], sprint_number=2,
            member=burndown_context["member"], report_date=date.fromordinal(start_date.toordinal() + 1),
        )

        response = authenticate(api_client, burndown_context["member"]).get(
            board_url(burndown_context),
            {"date_from": start_date.isoformat(), "date_to": start_date.isoformat()},
        )

        assert response.status_code == 200
        assert [row["id"] for row in response.data["entries"]] == [first.pk]

    def test_disabled_burndown_is_hidden_from_member_but_visible_to_admin(self, api_client, burndown_context):
        BurndownSprintAccess.objects.create(
            board=burndown_context["board"], sprint_number=2, access_state="disabled"
        )

        member_response = authenticate(api_client, burndown_context["member"]).get(board_url(burndown_context))
        assert member_response.status_code == 403

        admin_response = authenticate(api_client, burndown_context["admin"]).get(board_url(burndown_context))
        assert admin_response.status_code == 200
        assert admin_response.data["can_edit"] is True

    @pytest.mark.parametrize("params", [
        {"sprint_number": "0"},
        {"member_id": "0"},
        {"date_from": "not-a-date"},
        {"date_from": "2026-02-20", "date_to": "2026-02-01"},
    ])
    def test_invalid_query_returns_400(self, api_client, burndown_context, params):
        response = authenticate(api_client, burndown_context["owner"]).get(board_url(burndown_context), params)

        assert response.status_code == 400

    def test_filter_rejects_user_outside_board(self, api_client, burndown_context):
        response = authenticate(api_client, burndown_context["owner"]).get(
            board_url(burndown_context), {"member_id": burndown_context["outsider"].pk}
        )

        assert response.status_code == 400

    def test_post_creates_then_updates_member_daily_entry(self, api_client, burndown_context):
        report_date, _ = sprint_dates(burndown_context)
        client = authenticate(api_client, burndown_context["member"])
        payload = {"report_date": report_date.isoformat(), "estimated": 10, "done": 2, "description": "Started"}

        created = client.post(board_url(burndown_context), payload, format="json")
        updated = client.post(
            board_url(burndown_context), {**payload, "done": 4, "description": "Progress"}, format="json"
        )

        assert created.status_code == 201
        assert updated.status_code == 200
        assert BurndownDailyEntry.objects.filter(board=burndown_context["board"], member=burndown_context["member"]).count() == 1
        assert updated.data["done"] == 4
        assert updated.data["description"] == "Progress"

    def test_post_rejects_invalid_or_out_of_sprint_report(self, api_client, burndown_context):
        client = authenticate(api_client, burndown_context["member"])
        invalid = client.post(board_url(burndown_context), {"report_date": "bad"}, format="json")
        start_date, _ = sprint_dates(burndown_context)
        out_of_range = client.post(
            board_url(burndown_context), {"report_date": date.fromordinal(start_date.toordinal() - 1).isoformat()}, format="json"
        )

        assert invalid.status_code == 400
        assert out_of_range.status_code == 400

    def test_post_can_target_a_sprint_from_query_string(self, api_client, burndown_context):
        sprint_one_date, _ = sprint_dates(burndown_context, sprint_number=1)

        response = authenticate(api_client, burndown_context["member"]).post(
            f"{board_url(burndown_context)}?sprint_number=1",
            {"report_date": sprint_one_date.isoformat(), "done": 1},
            format="json",
        )

        assert response.status_code == 201
        assert BurndownDailyEntry.objects.get(pk=response.data["id"]).sprint_number == 1

    @pytest.mark.parametrize("access_state", ["disabled", "view_only"])
    def test_member_cannot_post_when_sprint_is_not_editable(self, api_client, burndown_context, access_state):
        BurndownSprintAccess.objects.create(
            board=burndown_context["board"], sprint_number=2, access_state=access_state
        )
        report_date, _ = sprint_dates(burndown_context)

        response = authenticate(api_client, burndown_context["member"]).post(
            board_url(burndown_context), {"report_date": report_date.isoformat()}, format="json"
        )

        assert response.status_code == 403

    def test_admin_can_post_when_sprint_is_view_only(self, api_client, burndown_context):
        BurndownSprintAccess.objects.create(
            board=burndown_context["board"], sprint_number=2, access_state="view_only"
        )
        report_date, _ = sprint_dates(burndown_context)

        response = authenticate(api_client, burndown_context["admin"]).post(
            board_url(burndown_context), {"report_date": report_date.isoformat(), "done": 1}, format="json"
        )

        assert response.status_code == 201


class TestBurndownAccessAPI:

    def test_requires_authentication(self, api_client, burndown_context):
        response = api_client.patch(access_url(burndown_context), {}, format="json")

        assert response.status_code == 401

    def test_nonmember_cannot_change_access(self, api_client, burndown_context):
        response = authenticate(api_client, burndown_context["outsider"]).patch(
            access_url(burndown_context), {"sprint_number": 2, "access_state": "disabled"}, format="json"
        )

        assert response.status_code == 403

    def test_regular_member_cannot_change_access(self, api_client, burndown_context):
        response = authenticate(api_client, burndown_context["member"]).patch(
            access_url(burndown_context), {"sprint_number": 2, "access_state": "disabled"}, format="json"
        )

        assert response.status_code == 403

    def test_admin_updates_access_for_only_selected_sprint(self, api_client, burndown_context):
        client = authenticate(api_client, burndown_context["admin"])
        response = client.patch(
            access_url(burndown_context), {"sprint_number": 2, "access_state": "view_only"}, format="json"
        )
        other_sprint = client.get(board_url(burndown_context), {"sprint_number": 3})

        assert response.status_code == 200
        assert response.data["access_state"] == "view_only"
        assert other_sprint.status_code == 200
        assert other_sprint.data["access_state"] == "editable"

    @pytest.mark.parametrize("payload", [
        {"sprint_number": 0, "access_state": "disabled"},
        {"sprint_number": 1, "access_state": "unknown"},
        {"access_state": "editable"},
    ])
    def test_invalid_access_payload_returns_400(self, api_client, burndown_context, payload):
        response = authenticate(api_client, burndown_context["admin"]).patch(
            access_url(burndown_context), payload, format="json"
        )

        assert response.status_code == 400


class TestBurndownCSVExportAPI:

    def test_requires_authentication(self, api_client, burndown_context):
        response = api_client.get(export_url(burndown_context))

        assert response.status_code == 401

    def test_exports_filtered_rows_and_neutralizes_csv_formulas(self, api_client, burndown_context):
        report_date, _ = sprint_dates(burndown_context)
        BurndownDailyEntry.objects.create(
            board=burndown_context["board"], sprint_number=2,
            member=burndown_context["member"], report_date=report_date,
            estimated=7, done=3, description="=SUM(A1:A2)",
        )

        response = authenticate(api_client, burndown_context["owner"]).get(
            export_url(burndown_context), {"member_id": burndown_context["member"].pk}
        )

        assert response.status_code == 200
        assert response["Content-Type"].startswith("text/csv")
        assert "burndown-sprint-2.csv" in response["Content-Disposition"]
        assert response.content.startswith("\ufeff".encode("utf-8"))
        rows = list(csv.reader(StringIO(response.content.decode("utf-8-sig"))))
        assert rows[0] == ["Date", "Member", "Estimated", "Done", "Description"]
        assert rows[1][2:] == ["7", "3", "'=SUM(A1:A2)"]

    def test_disabled_burndown_cannot_be_exported_by_member(self, api_client, burndown_context):
        BurndownSprintAccess.objects.create(
            board=burndown_context["board"], sprint_number=2, access_state="disabled"
        )

        response = authenticate(api_client, burndown_context["member"]).get(export_url(burndown_context))

        assert response.status_code == 403

    def test_export_rejects_member_outside_board(self, api_client, burndown_context):
        response = authenticate(api_client, burndown_context["owner"]).get(
            export_url(burndown_context), {"member_id": burndown_context["outsider"].pk}
        )

        assert response.status_code == 400

    def test_nonmember_cannot_export_board_data(self, api_client, burndown_context):
        response = authenticate(api_client, burndown_context["outsider"]).get(export_url(burndown_context))

        assert response.status_code == 403

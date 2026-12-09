import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from boards.models import BoardMember
from boards.tests.factories import BoardMemberFactory, UserFactory
from retrospectives.models import (
    Retrospective,
    RetrospectiveEntry,
    RetrospectiveReaction,
)
from retrospectives.tests.factories import (
    create_entry,
    create_reaction,
    create_retrospective,
    create_retrospective_board,
    create_retrospective_list,
)


pytestmark = pytest.mark.django_db


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def retro_context():
    owner = UserFactory(phone_number="09128880001")
    admin = UserFactory(phone_number="09128880002")
    member = UserFactory(phone_number="09128880003")
    outsider = UserFactory(phone_number="09128880004")
    board = create_retrospective_board(owner)
    BoardMemberFactory(board=board, user=admin, role=BoardMember.Role.ADMIN)
    BoardMemberFactory(board=board, user=member)
    retrospective = create_retrospective(
        board,
        owner,
        sprint_number=2,
        is_visible=True,
        is_editable=True,
    )
    retro_list = create_retrospective_list(retrospective)
    return {
        "owner": owner,
        "admin": admin,
        "member": member,
        "outsider": outsider,
        "board": board,
        "retrospective": retrospective,
        "list": retro_list,
    }


def authenticate(api_client, user):
    api_client.force_authenticate(user=user)
    return api_client


def retro_url(retro_context):
    return reverse(
        "retrospectives:retrospective-detail",
        kwargs={"retrospective_id": retro_context["retrospective"].pk},
    )


def board_retrospectives_url(retro_context):
    return reverse(
        "retrospectives:board-retrospectives",
        kwargs={"board_id": retro_context["board"].pk},
    )


def list_url(retro_context):
    return reverse(
        "retrospectives:retrospective-lists",
        kwargs={"retrospective_id": retro_context["retrospective"].pk},
    )


def list_detail_url(retro_context, retro_list=None):
    return reverse(
        "retrospectives:retrospective-list-detail",
        kwargs={
            "retrospective_id": retro_context["retrospective"].pk,
            "list_id": (retro_list or retro_context["list"]).pk,
        },
    )


def entries_url(retro_context, retro_list=None):
    return reverse(
        "retrospectives:retrospective-entries",
        kwargs={"list_id": (retro_list or retro_context["list"]).pk},
    )


def entry_url(entry):
    return reverse(
        "retrospectives:retrospective-entry-delete",
        kwargs={"entry_id": entry.pk},
    )


def review_url(entry):
    return reverse(
        "retrospectives:retrospective-entry-review",
        kwargs={"entry_id": entry.pk},
    )


def reaction_url(entry):
    return reverse(
        "retrospectives:retrospective-entry-reaction",
        kwargs={"entry_id": entry.pk},
    )


def reorder_url(retro_context, retro_list=None):
    return reverse(
        "retrospectives:retrospective-entries-reorder",
        kwargs={"list_id": (retro_list or retro_context["list"]).pk},
    )


class TestRetrospectivesAPI:

    def test_board_retrospectives_requires_authentication(self, api_client, retro_context):
        response = api_client.get(board_retrospectives_url(retro_context))
        assert response.status_code == 401

    def test_board_member_sees_only_published_retrospectives(
        self, api_client, retro_context
    ):
        hidden = create_retrospective(
            retro_context["board"], retro_context["owner"], sprint_number=3
        )

        response = authenticate(api_client, retro_context["member"]).get(
            board_retrospectives_url(retro_context)
        )

        assert response.status_code == 200
        assert [item["id"] for item in response.data] == [
            retro_context["retrospective"].pk
        ]
        assert hidden.pk not in [item["id"] for item in response.data]

    def test_admin_sees_unpublished_retrospectives(self, api_client, retro_context):
        hidden = create_retrospective(
            retro_context["board"],
            retro_context["owner"],
            sprint_number=3,
            is_visible=False,
        )

        response = authenticate(api_client, retro_context["admin"]).get(
            board_retrospectives_url(retro_context)
        )

        assert response.status_code == 200
        assert hidden.pk in [item["id"] for item in response.data]

    def test_non_member_cannot_list_board_retrospectives(self, api_client, retro_context):
        response = authenticate(api_client, retro_context["outsider"]).get(
            board_retrospectives_url(retro_context)
        )
        assert response.status_code == 403

    def test_admin_creates_retrospective_using_current_board_sprint(
        self, api_client, retro_context
    ):
        retro_context["board"].current_sprint_number = 7
        retro_context["board"].save(update_fields=["current_sprint_number"])

        response = authenticate(api_client, retro_context["admin"]).post(
            board_retrospectives_url(retro_context),
            {"title": "Sprint 7 review"},
            format="json",
        )

        assert response.status_code == 201
        assert response.data["sprint_number"] == 7
        assert response.data["is_visible"] is False
        assert response.data["is_editable"] is True

    def test_member_cannot_create_retrospective(self, api_client, retro_context):
        response = authenticate(api_client, retro_context["member"]).post(
            board_retrospectives_url(retro_context),
            {"title": "Not allowed"},
            format="json",
        )
        assert response.status_code == 403

    def test_non_board_manager_cannot_be_assigned_as_list_manager(
        self, api_client, retro_context
    ):
        response = authenticate(api_client, retro_context["admin"]).post(
            board_retrospectives_url(retro_context),
            {"sprint_number": 5, "list_manager_ids": [retro_context["outsider"].pk]},
            format="json",
        )
        assert response.status_code == 400

    def test_member_cannot_get_unpublished_retrospective(self, api_client, retro_context):
        retro_context["retrospective"].is_visible = False
        retro_context["retrospective"].save(update_fields=["is_visible"])

        response = authenticate(api_client, retro_context["member"]).get(
            retro_url(retro_context)
        )

        assert response.status_code == 404

    def test_admin_can_get_unpublished_retrospective(self, api_client, retro_context):
        retro_context["retrospective"].is_visible = False
        retro_context["retrospective"].save(update_fields=["is_visible"])

        response = authenticate(api_client, retro_context["admin"]).get(
            retro_url(retro_context)
        )

        assert response.status_code == 200
        assert response.data["is_visible"] is False

    def test_admin_updates_visibility_editability_and_list_managers(
        self, api_client, retro_context
    ):
        response = authenticate(api_client, retro_context["admin"]).patch(
            retro_url(retro_context),
            {
                "is_visible": True,
                "is_editable": False,
                "list_manager_ids": [retro_context["member"].pk],
            },
            format="json",
        )

        assert response.status_code == 200
        assert response.data["is_visible"] is True
        assert response.data["is_editable"] is False
        assert response.data["list_manager_ids"] == [retro_context["member"].pk]

    def test_member_cannot_change_retrospective_settings(self, api_client, retro_context):
        response = authenticate(api_client, retro_context["member"]).patch(
            retro_url(retro_context), {"is_visible": False}, format="json"
        )
        assert response.status_code == 403

    def test_admin_cannot_assign_non_member_as_list_manager_on_update(
        self, api_client, retro_context
    ):
        response = authenticate(api_client, retro_context["admin"]).patch(
            retro_url(retro_context),
            {"list_manager_ids": [retro_context["outsider"].pk]},
            format="json",
        )
        assert response.status_code == 400

    def test_admin_deletes_retrospective_and_cascades_lists(self, api_client, retro_context):
        retrospective_id = retro_context["retrospective"].pk

        response = authenticate(api_client, retro_context["admin"]).delete(
            retro_url(retro_context)
        )

        assert response.status_code == 204
        assert not Retrospective.objects.filter(pk=retrospective_id).exists()

    def test_member_cannot_delete_retrospective(self, api_client, retro_context):
        response = authenticate(api_client, retro_context["member"]).delete(
            retro_url(retro_context)
        )
        assert response.status_code == 403

    def test_non_member_cannot_get_retrospective(self, api_client, retro_context):
        response = authenticate(api_client, retro_context["outsider"]).get(
            retro_url(retro_context)
        )
        assert response.status_code == 403


class TestRetrospectiveListsAPI:

    def test_list_manager_creates_list_with_pending_initial_comment(
        self, api_client, retro_context
    ):
        retro_context["retrospective"].list_managers.add(retro_context["member"])

        response = authenticate(api_client, retro_context["member"]).post(
            list_url(retro_context),
            {
                "name": "Went well",
                "description": "Keep doing this",
                "position": 2,
                "initial_comment": "Pairing helped.",
            },
            format="json",
        )

        assert response.status_code == 201
        initial = response.data["entries"][0]
        assert initial["content"] == "Pairing helped."
        assert initial["is_initial"] is True
        assert initial["status"] == "pending"
        assert initial["is_anonymous"] is False

    def test_admin_creates_list_with_accepted_initial_comment(self, api_client, retro_context):
        response = authenticate(api_client, retro_context["admin"]).post(
            list_url(retro_context),
            {"name": "Admin list", "initial_comment": "Initial thought"},
            format="json",
        )
        assert response.status_code == 201
        assert response.data["entries"][0]["status"] == "accepted"
        assert response.data["entries"][0]["published_at"] is not None

    def test_initial_comment_is_required(self, api_client, retro_context):
        retro_context["retrospective"].list_managers.add(retro_context["member"])
        response = authenticate(api_client, retro_context["member"]).post(
            list_url(retro_context), {"name": "Missing initial"}, format="json"
        )
        assert response.status_code == 400

    def test_duplicate_list_name_is_rejected_case_insensitively(
        self, api_client, retro_context
    ):
        retro_context["retrospective"].list_managers.add(retro_context["member"])
        response = authenticate(api_client, retro_context["member"]).post(
            list_url(retro_context),
            {"name": retro_context["list"].name.upper(), "initial_comment": "First note"},
            format="json",
        )
        assert response.status_code == 400

    def test_unassigned_member_cannot_create_list(self, api_client, retro_context):
        response = authenticate(api_client, retro_context["member"]).post(
            list_url(retro_context),
            {"name": "No access", "initial_comment": "First note"},
            format="json",
        )
        assert response.status_code == 403

    def test_list_manager_cannot_create_list_when_retrospective_is_read_only(
        self, api_client, retro_context
    ):
        retro_context["retrospective"].list_managers.add(retro_context["member"])
        retro_context["retrospective"].is_editable = False
        retro_context["retrospective"].save(update_fields=["is_editable"])
        response = authenticate(api_client, retro_context["member"]).post(
            list_url(retro_context),
            {"name": "Read only", "initial_comment": "Cannot create"},
            format="json",
        )
        assert response.status_code == 403

    def test_non_member_cannot_create_list(self, api_client, retro_context):
        response = authenticate(api_client, retro_context["outsider"]).post(
            list_url(retro_context),
            {"name": "Outsider list", "initial_comment": "No access"},
            format="json",
        )
        assert response.status_code == 403

    def test_list_manager_renames_list(self, api_client, retro_context):
        retro_context["retrospective"].list_managers.add(retro_context["member"])
        response = authenticate(api_client, retro_context["member"]).patch(
            list_detail_url(retro_context), {"name": "Improvement"}, format="json"
        )
        assert response.status_code == 200
        assert response.data["name"] == "Improvement"

    def test_duplicate_rename_returns_400(self, api_client, retro_context):
        retro_context["retrospective"].list_managers.add(retro_context["member"])
        create_retrospective_list(retro_context["retrospective"], name="Other")
        response = authenticate(api_client, retro_context["member"]).patch(
            list_detail_url(retro_context), {"name": " other "}, format="json"
        )
        assert response.status_code == 400

    def test_list_manager_cannot_rename_when_retrospective_is_read_only(
        self, api_client, retro_context
    ):
        retro_context["retrospective"].list_managers.add(retro_context["member"])
        retro_context["retrospective"].is_editable = False
        retro_context["retrospective"].save(update_fields=["is_editable"])
        response = authenticate(api_client, retro_context["member"]).patch(
            list_detail_url(retro_context), {"name": "Blocked"}, format="json"
        )
        assert response.status_code == 403

    def test_assigned_list_manager_deletes_list(self, api_client, retro_context):
        retro_context["retrospective"].list_managers.add(retro_context["member"])
        list_id = retro_context["list"].pk
        response = authenticate(api_client, retro_context["member"]).delete(
            list_detail_url(retro_context)
        )
        assert response.status_code == 204
        assert not retro_context["retrospective"].lists.filter(pk=list_id).exists()

    def test_unassigned_member_cannot_rename_or_delete_list(self, api_client, retro_context):
        client = authenticate(api_client, retro_context["member"])
        rename_response = client.patch(
            list_detail_url(retro_context), {"name": "Forbidden"}, format="json"
        )
        delete_response = client.delete(list_detail_url(retro_context))
        assert rename_response.status_code == 403
        assert delete_response.status_code == 403

    def test_list_manager_cannot_delete_when_retrospective_is_read_only(
        self, api_client, retro_context
    ):
        retro_context["retrospective"].list_managers.add(retro_context["member"])
        retro_context["retrospective"].is_editable = False
        retro_context["retrospective"].save(update_fields=["is_editable"])
        response = authenticate(api_client, retro_context["member"]).delete(
            list_detail_url(retro_context)
        )
        assert response.status_code == 403

    def test_list_manager_cannot_manage_lists_before_retrospective_is_published(
        self, api_client, retro_context
    ):
        retro_context["retrospective"].list_managers.add(retro_context["member"])
        retro_context["retrospective"].is_visible = False
        retro_context["retrospective"].save(update_fields=["is_visible"])
        client = authenticate(api_client, retro_context["member"])
        create_response = client.post(
            list_url(retro_context),
            {"name": "Hidden", "initial_comment": "Cannot add yet"},
            format="json",
        )
        rename_response = client.patch(
            list_detail_url(retro_context), {"name": "Hidden"}, format="json"
        )
        delete_response = client.delete(list_detail_url(retro_context))
        assert create_response.status_code == 404
        assert rename_response.status_code == 404
        assert delete_response.status_code == 404


class TestRetrospectiveEntriesAPI:

    def test_member_comment_is_pending_and_supports_anonymous_authoring(
        self, api_client, retro_context
    ):
        response = authenticate(api_client, retro_context["member"]).post(
            entries_url(retro_context),
            {"content": "Needs improvement", "is_anonymous": True},
            format="json",
        )
        assert response.status_code == 201
        assert response.data["status"] == "pending"
        assert response.data["created_by"] is None
        assert response.data["can_delete"] is True
        assert response.data["is_anonymous"] is True

    def test_admin_comment_is_accepted_immediately(self, api_client, retro_context):
        response = authenticate(api_client, retro_context["admin"]).post(
            entries_url(retro_context),
            {"content": "Admin comment"},
            format="json",
        )
        assert response.status_code == 201
        assert response.data["status"] == "accepted"
        assert response.data["published_by"]["id"] == retro_context["admin"].pk

    def test_read_only_retrospective_rejects_member_comment(self, api_client, retro_context):
        retro_context["retrospective"].is_editable = False
        retro_context["retrospective"].save(update_fields=["is_editable"])
        response = authenticate(api_client, retro_context["member"]).post(
            entries_url(retro_context), {"content": "Blocked"}, format="json"
        )
        assert response.status_code == 403

    def test_non_member_cannot_add_comment(self, api_client, retro_context):
        response = authenticate(api_client, retro_context["outsider"]).post(
            entries_url(retro_context), {"content": "No access"}, format="json"
        )
        assert response.status_code == 403

    def test_member_cannot_add_comment_to_unpublished_retrospective(
        self, api_client, retro_context
    ):
        retro_context["retrospective"].is_visible = False
        retro_context["retrospective"].save(update_fields=["is_visible"])
        response = authenticate(api_client, retro_context["member"]).post(
            entries_url(retro_context), {"content": "Not published"}, format="json"
        )
        assert response.status_code == 404

    def test_admin_accepts_comment_and_records_publisher(self, api_client, retro_context):
        entry = create_entry(
            retro_context["list"], retro_context["member"], content="Needs review"
        )
        response = authenticate(api_client, retro_context["admin"]).post(
            review_url(entry), {"status": "accepted"}, format="json"
        )
        assert response.status_code == 200
        assert response.data["status"] == "accepted"
        assert response.data["is_visible"] is True
        assert response.data["published_by"]["id"] == retro_context["admin"].pk
        assert response.data["published_at"] is not None

    def test_admin_rejects_comment_and_hides_it(self, api_client, retro_context):
        entry = create_entry(
            retro_context["list"], retro_context["member"], content="Rejected"
        )
        response = authenticate(api_client, retro_context["admin"]).post(
            review_url(entry), {"status": "rejected"}, format="json"
        )
        assert response.status_code == 200
        assert response.data["status"] == "rejected"
        assert response.data["is_visible"] is False
        assert response.data["published_by"] is None

    def test_admin_can_hide_accepted_comment_later(self, api_client, retro_context):
        entry = create_entry(
            retro_context["list"],
            retro_context["member"],
            status=RetrospectiveEntry.Status.ACCEPTED,
        )
        response = authenticate(api_client, retro_context["admin"]).post(
            review_url(entry), {"is_visible": False}, format="json"
        )
        assert response.status_code == 200
        assert response.data["is_visible"] is False

    def test_admin_cannot_set_visibility_before_accepting(self, api_client, retro_context):
        entry = create_entry(retro_context["list"], retro_context["member"])
        response = authenticate(api_client, retro_context["admin"]).post(
            review_url(entry), {"is_visible": True}, format="json"
        )
        assert response.status_code == 400

    def test_non_admin_cannot_review_comment(self, api_client, retro_context):
        entry = create_entry(retro_context["list"], retro_context["member"])
        response = authenticate(api_client, retro_context["member"]).post(
            review_url(entry), {"status": "accepted"}, format="json"
        )
        assert response.status_code == 403

    def test_non_member_cannot_review_comment(self, api_client, retro_context):
        entry = create_entry(retro_context["list"], retro_context["member"])
        response = authenticate(api_client, retro_context["outsider"]).post(
            review_url(entry), {"status": "accepted"}, format="json"
        )
        assert response.status_code == 403

    def test_empty_review_request_returns_400(self, api_client, retro_context):
        entry = create_entry(retro_context["list"], retro_context["member"])
        response = authenticate(api_client, retro_context["admin"]).post(
            review_url(entry), {}, format="json"
        )
        assert response.status_code == 400

    def test_member_only_sees_own_pending_and_visible_accepted_entries(
        self, api_client, retro_context
    ):
        own_pending = create_entry(
            retro_context["list"], retro_context["member"], content="Own pending"
        )
        create_entry(retro_context["list"], retro_context["admin"], content="Other pending")
        visible = create_entry(
            retro_context["list"],
            retro_context["admin"],
            content="Visible",
            status=RetrospectiveEntry.Status.ACCEPTED,
            is_visible=True,
        )
        create_entry(
            retro_context["list"],
            retro_context["admin"],
            content="Hidden accepted",
            status=RetrospectiveEntry.Status.ACCEPTED,
            is_visible=False,
        )

        response = authenticate(api_client, retro_context["member"]).get(
            retro_url(retro_context)
        )

        assert response.status_code == 200
        returned = response.data["lists"][0]["entries"]
        returned_ids = {entry["id"] for entry in returned}
        assert returned_ids == {own_pending.pk, visible.pk}

    def test_member_gets_own_reaction_but_not_reactor_identities(
        self, api_client, retro_context
    ):
        entry = create_entry(
            retro_context["list"],
            retro_context["admin"],
            status=RetrospectiveEntry.Status.ACCEPTED,
        )
        create_reaction(entry, retro_context["member"], reaction="like")
        create_reaction(entry, retro_context["admin"], reaction="dislike")

        response = authenticate(api_client, retro_context["member"]).get(
            retro_url(retro_context)
        )

        serialized_entry = response.data["lists"][0]["entries"][0]
        assert serialized_entry["my_reaction"] == "like"
        assert serialized_entry["reactions"] == {"like": 1, "dislike": 1}
        assert serialized_entry["reaction_users"] == {"like": [], "dislike": []}

    def test_admin_can_see_reactor_identities(self, api_client, retro_context):
        entry = create_entry(
            retro_context["list"],
            retro_context["member"],
            status=RetrospectiveEntry.Status.ACCEPTED,
        )
        create_reaction(entry, retro_context["member"], reaction="like")

        response = authenticate(api_client, retro_context["admin"]).get(
            retro_url(retro_context)
        )

        users = response.data["lists"][0]["entries"][0]["reaction_users"]["like"]
        assert users == [
            {"id": retro_context["member"].pk, "display_name": retro_context["member"].display_name}
        ]

    def test_author_can_delete_own_anonymous_comment(self, api_client, retro_context):
        entry = create_entry(
            retro_context["list"],
            retro_context["member"],
            is_anonymous=True,
        )
        response = authenticate(api_client, retro_context["member"]).delete(entry_url(entry))
        assert response.status_code == 204
        assert not RetrospectiveEntry.objects.filter(pk=entry.pk).exists()

    def test_admin_cannot_delete_another_users_comment(self, api_client, retro_context):
        entry = create_entry(retro_context["list"], retro_context["member"])
        response = authenticate(api_client, retro_context["admin"]).delete(entry_url(entry))
        assert response.status_code == 403
        assert RetrospectiveEntry.objects.filter(pk=entry.pk).exists()

    def test_non_member_cannot_delete_comment(self, api_client, retro_context):
        entry = create_entry(retro_context["list"], retro_context["member"])
        response = authenticate(api_client, retro_context["outsider"]).delete(entry_url(entry))
        assert response.status_code == 403

    def test_manager_reorders_all_visible_entries(self, api_client, retro_context):
        retro_context["retrospective"].list_managers.add(retro_context["member"])
        first = create_entry(
            retro_context["list"],
            retro_context["admin"],
            content="First",
            status=RetrospectiveEntry.Status.ACCEPTED,
            position=0,
        )
        second = create_entry(
            retro_context["list"],
            retro_context["admin"],
            content="Second",
            status=RetrospectiveEntry.Status.ACCEPTED,
            position=1,
        )

        response = authenticate(api_client, retro_context["member"]).post(
            reorder_url(retro_context), {"entry_ids": [second.pk, first.pk]}, format="json"
        )

        assert response.status_code == 200
        assert [item["id"] for item in response.data] == [second.pk, first.pk]
        first.refresh_from_db()
        second.refresh_from_db()
        assert second.position == 0
        assert first.position == 1

    def test_manager_reorder_keeps_pending_entries_after_visible_entries(
        self, api_client, retro_context
    ):
        retro_context["retrospective"].list_managers.add(retro_context["member"])
        visible = create_entry(
            retro_context["list"],
            retro_context["admin"],
            status=RetrospectiveEntry.Status.ACCEPTED,
            position=4,
        )
        pending = create_entry(
            retro_context["list"], retro_context["member"], position=1
        )
        response = authenticate(api_client, retro_context["member"]).post(
            reorder_url(retro_context), {"entry_ids": [visible.pk]}, format="json"
        )
        assert response.status_code == 200
        visible.refresh_from_db()
        pending.refresh_from_db()
        assert visible.position == 0
        assert pending.position == 1

    def test_manager_cannot_reorder_before_retrospective_is_published(
        self, api_client, retro_context
    ):
        retro_context["retrospective"].list_managers.add(retro_context["member"])
        retro_context["retrospective"].is_visible = False
        retro_context["retrospective"].save(update_fields=["is_visible"])
        response = authenticate(api_client, retro_context["member"]).post(
            reorder_url(retro_context), {"entry_ids": []}, format="json"
        )
        assert response.status_code == 404

    def test_reorder_rejects_missing_or_duplicate_entry_ids(self, api_client, retro_context):
        retro_context["retrospective"].list_managers.add(retro_context["member"])
        entry = create_entry(
            retro_context["list"],
            retro_context["admin"],
            status=RetrospectiveEntry.Status.ACCEPTED,
        )
        response = authenticate(api_client, retro_context["member"]).post(
            reorder_url(retro_context), {"entry_ids": [entry.pk, entry.pk]}, format="json"
        )
        assert response.status_code == 400

    def test_non_member_cannot_reorder_entries(self, api_client, retro_context):
        response = authenticate(api_client, retro_context["outsider"]).post(
            reorder_url(retro_context), {"entry_ids": []}, format="json"
        )
        assert response.status_code == 403

    def test_member_without_list_manager_role_cannot_reorder_entries(
        self, api_client, retro_context
    ):
        response = authenticate(api_client, retro_context["member"]).post(
            reorder_url(retro_context), {"entry_ids": []}, format="json"
        )
        assert response.status_code == 403

    def test_admin_can_reorder_pending_entries(self, api_client, retro_context):
        pending = create_entry(
            retro_context["list"], retro_context["member"], content="Pending"
        )
        accepted = create_entry(
            retro_context["list"],
            retro_context["admin"],
            content="Accepted",
            status=RetrospectiveEntry.Status.ACCEPTED,
        )
        response = authenticate(api_client, retro_context["admin"]).post(
            reorder_url(retro_context),
            {"entry_ids": [pending.pk, accepted.pk]},
            format="json",
        )
        assert response.status_code == 200
        assert [item["id"] for item in response.data] == [pending.pk, accepted.pk]

    def test_member_reacts_and_replaces_previous_reaction(self, api_client, retro_context):
        entry = create_entry(
            retro_context["list"],
            retro_context["admin"],
            status=RetrospectiveEntry.Status.ACCEPTED,
        )
        client = authenticate(api_client, retro_context["member"])
        url = reaction_url(entry)

        first = client.post(url, {"reaction": "like"}, format="json")
        second = client.post(url, {"reaction": "dislike"}, format="json")

        assert first.status_code == 200
        assert second.status_code == 200
        assert second.data == {"entry_id": entry.pk, "reaction": "dislike"}
        assert entry.reactions.count() == 1
        assert entry.reactions.get().reaction == "dislike"

    def test_invalid_reaction_returns_400(self, api_client, retro_context):
        entry = create_entry(
            retro_context["list"],
            retro_context["admin"],
            status=RetrospectiveEntry.Status.ACCEPTED,
        )
        response = authenticate(api_client, retro_context["member"]).post(
            reaction_url(entry), {"reaction": "love"}, format="json"
        )
        assert response.status_code == 400

    def test_member_cannot_react_to_hidden_accepted_comment(self, api_client, retro_context):
        entry = create_entry(
            retro_context["list"],
            retro_context["admin"],
            status=RetrospectiveEntry.Status.ACCEPTED,
            is_visible=False,
        )
        response = authenticate(api_client, retro_context["member"]).post(
            reaction_url(entry), {"reaction": "like"}, format="json"
        )
        assert response.status_code == 404

    def test_member_cannot_react_to_pending_comment(self, api_client, retro_context):
        entry = create_entry(retro_context["list"], retro_context["member"])
        response = authenticate(api_client, retro_context["member"]).post(
            reaction_url(entry), {"reaction": "like"}, format="json"
        )
        assert response.status_code == 404

    def test_non_member_cannot_react_to_comment(self, api_client, retro_context):
        entry = create_entry(
            retro_context["list"],
            retro_context["admin"],
            status=RetrospectiveEntry.Status.ACCEPTED,
        )
        response = authenticate(api_client, retro_context["outsider"]).post(
            reaction_url(entry), {"reaction": "like"}, format="json"
        )
        assert response.status_code == 403

    def test_admin_can_react_to_hidden_accepted_comment(self, api_client, retro_context):
        entry = create_entry(
            retro_context["list"],
            retro_context["member"],
            status=RetrospectiveEntry.Status.ACCEPTED,
            is_visible=False,
        )
        response = authenticate(api_client, retro_context["admin"]).post(
            reaction_url(entry), {"reaction": "like"}, format="json"
        )
        assert response.status_code == 200

    def test_member_cannot_react_when_retrospective_is_read_only(
        self, api_client, retro_context
    ):
        retro_context["retrospective"].is_editable = False
        retro_context["retrospective"].save(update_fields=["is_editable"])
        entry = create_entry(
            retro_context["list"],
            retro_context["admin"],
            status=RetrospectiveEntry.Status.ACCEPTED,
        )
        response = authenticate(api_client, retro_context["member"]).post(
            reaction_url(entry), {"reaction": "like"}, format="json"
        )
        assert response.status_code == 403

    def test_member_removes_own_reaction(self, api_client, retro_context):
        entry = create_entry(
            retro_context["list"],
            retro_context["admin"],
            status=RetrospectiveEntry.Status.ACCEPTED,
        )
        create_reaction(entry, retro_context["member"])

        response = authenticate(api_client, retro_context["member"]).delete(
            reaction_url(entry)
        )

        assert response.status_code == 204
        assert not entry.reactions.filter(user=retro_context["member"]).exists()

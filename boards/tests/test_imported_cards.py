from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APIClient

import pytest

from boards.models import (
    BoardList,
    BoardMember,
    Card,
    CardChecklist,
    CardLabel,
    ImportedCard,
)
from boards.tests.factories import (
    BoardFactory,
    BoardMemberFactory,
    UserFactory,
)


pytestmark = pytest.mark.django_db


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def owner():
    return UserFactory()


@pytest.fixture
def board(owner):
    return BoardFactory(owner=owner)


@pytest.fixture
def owner_client(api_client, owner):
    api_client.force_authenticate(user=owner)
    return api_client


def _upload_csv(client, board, content, name="cards.csv"):
    upload = SimpleUploadedFile(
        name, content.encode("utf-8"), content_type="text/csv"
    )
    return client.post(
        reverse("boards:imported-cards-import", args=[board.pk]),
        {"file": upload},
        format="multipart",
    )


# =========================================================
# MY ROLE
# =========================================================


class TestBoardMyRole:
    def test_requires_authentication(self, api_client, board):
        response = api_client.get(
            reverse("boards:board-my-role", args=[board.pk])
        )
        assert response.status_code == 401

    def test_owner_can_manage(self, owner_client, board):
        response = owner_client.get(
            reverse("boards:board-my-role", args=[board.pk])
        )
        assert response.status_code == 200
        assert response.data["role"] == "owner"
        assert response.data["can_manage"] is True

    def test_admin_can_manage(self, api_client, board):
        admin = UserFactory()
        BoardMemberFactory(
            board=board, user=admin, role=BoardMember.Role.ADMIN
        )
        api_client.force_authenticate(user=admin)
        response = api_client.get(
            reverse("boards:board-my-role", args=[board.pk])
        )
        assert response.status_code == 200
        assert response.data["role"] == "admin"
        assert response.data["can_manage"] is True

    def test_observer_cannot_manage(self, api_client, board):
        member = UserFactory()
        BoardMemberFactory(board=board, user=member)
        api_client.force_authenticate(user=member)
        response = api_client.get(
            reverse("boards:board-my-role", args=[board.pk])
        )
        assert response.status_code == 200
        assert response.data["role"] == "member"
        assert response.data["can_manage"] is False

    def test_public_viewer_cannot_manage(self, api_client):
        public_board = BoardFactory(is_public=True)
        viewer = UserFactory()
        api_client.force_authenticate(user=viewer)
        response = api_client.get(
            reverse("boards:board-my-role", args=[public_board.pk])
        )
        assert response.status_code == 200
        assert response.data["role"] == "viewer"
        assert response.data["can_manage"] is False

    def test_private_board_without_access_is_forbidden(
        self, api_client, board
    ):
        stranger = UserFactory()
        api_client.force_authenticate(user=stranger)
        response = api_client.get(
            reverse("boards:board-my-role", args=[board.pk])
        )
        assert response.status_code == 403

    def test_missing_board_returns_404(self, owner_client):
        response = owner_client.get(
            reverse("boards:board-my-role", args=[999999])
        )
        assert response.status_code == 404


# =========================================================
# TEMPLATE
# =========================================================


class TestImportTemplate:
    def test_requires_authentication(self, api_client):
        response = api_client.get(reverse("boards:import-template"))
        assert response.status_code == 401

    def test_downloads_csv_template(self, owner_client):
        response = owner_client.get(reverse("boards:import-template"))
        assert response.status_code == 200
        assert response["Content-Type"].startswith("text/csv")
        assert "card-import-template.csv" in response["Content-Disposition"]
        body = response.content.decode("utf-8-sig")
        header = body.splitlines()[0]
        assert header == (
            "Title,Description,Priority,Story Points,Due Date,Labels,Checklist"
        )


# =========================================================
# IMPORT
# =========================================================


class TestImportCsv:
    def test_owner_imports_valid_rows(self, owner_client, board):
        content = (
            "Title,Description,Priority,Story Points,Due Date,Labels,Checklist\n"
            "Fix login bug,Investigate retries,high,5,2026-12-15T09:00:00Z,"
            "Backend;Bug,Reproduce|Write fix\n"
            "Update dashboard,,medium,3,,Frontend,\n"
        )
        response = _upload_csv(owner_client, board, content)
        assert response.status_code == 200
        assert response.data["imported_count"] == 2
        assert response.data["error_count"] == 0

        cards = list(
            ImportedCard.objects.filter(board=board).order_by("position")
        )
        assert len(cards) == 2
        first = cards[0]
        assert first.title == "Fix login bug"
        assert first.priority == "high"
        assert first.story_point == 5
        assert first.label_names == ["Backend", "Bug"]
        assert first.checklist_items == ["Reproduce", "Write fix"]
        assert first.due_date is not None
        # Labels are not created until transfer.
        assert CardLabel.objects.filter(board=board).count() == 0

    def test_invalid_rows_are_reported_and_skipped(
        self, owner_client, board
    ):
        content = (
            "Title,Priority,Story Points\n"
            ",high,5\n"
            "Valid card,low,2\n"
            "Bad priority,urgent,1\n"
            "Bad points,medium,abc\n"
        )
        response = _upload_csv(owner_client, board, content)
        assert response.status_code == 200
        assert response.data["imported_count"] == 1
        assert response.data["error_count"] == 3
        fields = {error["field"] for error in response.data["errors"]}
        assert fields == {"title", "priority", "story points"}
        assert ImportedCard.objects.filter(board=board).count() == 1

    def test_missing_title_column_returns_400(self, owner_client, board):
        content = "Name,Priority\nSomething,high\n"
        response = _upload_csv(owner_client, board, content)
        assert response.status_code == 400
        assert "file" in response.data

    def test_missing_file_returns_400(self, owner_client, board):
        response = owner_client.post(
            reverse("boards:imported-cards-import", args=[board.pk]),
            {},
            format="multipart",
        )
        assert response.status_code == 400

    def test_upload_appends_to_existing_staged_cards(
        self, owner_client, board
    ):
        first = _upload_csv(
            owner_client, board, "Title\nFirst\n"
        )
        assert first.data["imported_count"] == 1
        second = _upload_csv(
            owner_client, board, "Title\nSecond\n"
        )
        assert second.data["imported_count"] == 1
        titles = list(
            ImportedCard.objects.filter(board=board)
            .order_by("position")
            .values_list("title", flat=True)
        )
        assert titles == ["First", "Second"]

    def test_member_cannot_import(self, api_client, board):
        member = UserFactory()
        BoardMemberFactory(board=board, user=member)
        api_client.force_authenticate(user=member)
        response = _upload_csv(api_client, board, "Title\nX\n")
        assert response.status_code == 403

    def test_rejects_non_csv_extension(self, owner_client, board):
        upload = SimpleUploadedFile(
            "cards.txt", b"Title\nX\n", content_type="text/csv"
        )
        response = owner_client.post(
            reverse("boards:imported-cards-import", args=[board.pk]),
            {"file": upload},
            format="multipart",
        )
        assert response.status_code == 400
        assert "file" in response.data

    def test_rejects_non_csv_content_type(self, owner_client, board):
        upload = SimpleUploadedFile(
            "cards.csv",
            b"Title\nX\n",
            content_type="application/octet-stream",
        )
        response = owner_client.post(
            reverse("boards:imported-cards-import", args=[board.pk]),
            {"file": upload},
            format="multipart",
        )
        assert response.status_code == 400
        assert "file" in response.data

    def test_rejects_binary_content_disguised_as_csv(
        self, owner_client, board
    ):
        upload = SimpleUploadedFile(
            "cards.csv",
            b"\x89PNG\r\n\x1a\n" + b"0" * 20,
            content_type="text/csv",
        )
        response = owner_client.post(
            reverse("boards:imported-cards-import", args=[board.pk]),
            {"file": upload},
            format="multipart",
        )
        assert response.status_code == 400
        assert "file" in response.data

    def test_rejects_file_over_size_limit(
        self, owner_client, board, monkeypatch
    ):
        from boards.views import imported_card_views

        monkeypatch.setattr(imported_card_views, "MAX_FILE_SIZE", 10)
        upload = SimpleUploadedFile(
            "cards.csv", b"Title\n" + b"x" * 50, content_type="text/csv"
        )
        response = owner_client.post(
            reverse("boards:imported-cards-import", args=[board.pk]),
            {"file": upload},
            format="multipart",
        )
        assert response.status_code == 400
        assert "file" in response.data

    def test_file_size_limit_is_50_mb(self):
        from boards.services.csv_import_service import MAX_FILE_SIZE

        assert MAX_FILE_SIZE == 50 * 1024 * 1024


# =========================================================
# LIST / EDIT / DELETE STAGED CARDS
# =========================================================


class TestStagedCards:
    def test_list_staged_cards(self, owner_client, board):
        ImportedCard.objects.create(
            board=board, created_by=board.owner, title="A"
        )
        response = owner_client.get(
            reverse("boards:imported-cards", args=[board.pk])
        )
        assert response.status_code == 200
        assert len(response.data) == 1
        assert response.data[0]["title"] == "A"

    def test_member_cannot_list_staged_cards(self, api_client, board):
        member = UserFactory()
        BoardMemberFactory(board=board, user=member)
        api_client.force_authenticate(user=member)
        response = api_client.get(
            reverse("boards:imported-cards", args=[board.pk])
        )
        assert response.status_code == 403

    def test_patch_staged_card(self, owner_client, board):
        member = UserFactory()
        BoardMemberFactory(board=board, user=member)
        imported = ImportedCard.objects.create(
            board=board, created_by=board.owner, title="Old"
        )
        response = owner_client.patch(
            reverse("boards:imported-card-detail", args=[imported.pk]),
            {
                "title": "New",
                "priority": "low",
                "label_names": ["Alpha", "alpha", "Beta"],
                "checklist_items": ["One", "Two"],
                "assignee_ids": [member.pk],
            },
            format="json",
        )
        assert response.status_code == 200
        imported.refresh_from_db()
        assert imported.title == "New"
        assert imported.priority == "low"
        assert imported.label_names == ["Alpha", "Beta"]
        assert imported.checklist_items == ["One", "Two"]
        assert list(imported.assignees.values_list("pk", flat=True)) == [
            member.pk
        ]

    def test_assignee_must_belong_to_board(self, owner_client, board):
        stranger = UserFactory()
        imported = ImportedCard.objects.create(
            board=board, created_by=board.owner, title="Old"
        )
        response = owner_client.patch(
            reverse("boards:imported-card-detail", args=[imported.pk]),
            {"assignee_ids": [stranger.pk]},
            format="json",
        )
        assert response.status_code == 400
        assert "assignee_ids" in response.data

    def test_delete_staged_card(self, owner_client, board):
        imported = ImportedCard.objects.create(
            board=board, created_by=board.owner, title="Old"
        )
        response = owner_client.delete(
            reverse("boards:imported-card-detail", args=[imported.pk])
        )
        assert response.status_code == 204
        assert not ImportedCard.objects.filter(pk=imported.pk).exists()

    def test_patch_staged_card_with_label_ids(self, owner_client, board):
        backend = CardLabel.objects.create(board=board, name="Backend")
        bug = CardLabel.objects.create(board=board, name="Bug")
        imported = ImportedCard.objects.create(
            board=board, created_by=board.owner, title="Card"
        )
        response = owner_client.patch(
            reverse("boards:imported-card-detail", args=[imported.pk]),
            {"label_ids": [backend.pk, bug.pk]},
            format="json",
        )
        assert response.status_code == 200
        imported.refresh_from_db()
        assert imported.label_names == ["Backend", "Bug"]
        resolved = response.data["labels"]
        assert {label["id"] for label in resolved} == {backend.pk, bug.pk}

    def test_label_ids_from_other_board_rejected(self, owner_client, board):
        other_board = BoardFactory()
        foreign_label = CardLabel.objects.create(
            board=other_board, name="Foreign"
        )
        imported = ImportedCard.objects.create(
            board=board, created_by=board.owner, title="Card"
        )
        response = owner_client.patch(
            reverse("boards:imported-card-detail", args=[imported.pk]),
            {"label_ids": [foreign_label.pk]},
            format="json",
        )
        assert response.status_code == 400
        assert "label_ids" in response.data

    def test_list_returns_resolved_labels(self, owner_client, board):
        CardLabel.objects.create(board=board, name="Backend")
        ImportedCard.objects.create(
            board=board,
            created_by=board.owner,
            title="Card",
            label_names=["Backend", "Not Yet Created"],
        )
        response = owner_client.get(
            reverse("boards:imported-cards", args=[board.pk])
        )
        assert response.status_code == 200
        labels = response.data[0]["labels"]
        by_name = {label["name"]: label for label in labels}
        assert by_name["Backend"]["id"] is not None
        assert by_name["Not Yet Created"]["id"] is None


# =========================================================
# TRANSFER
# =========================================================


class TestTransfer:
    def test_transfer_creates_cards_and_removes_staged(
        self, owner_client, board
    ):
        board_list = BoardList.objects.create(
            board=board, name="To Do", position=0
        )
        member = UserFactory()
        BoardMemberFactory(board=board, user=member)

        imported = ImportedCard.objects.create(
            board=board,
            created_by=board.owner,
            title="Imported card",
            description="desc",
            priority="high",
            story_point=5,
            label_names=["Backend", "New Label"],
            checklist_items=["Step 1", "Step 2"],
            position=0,
        )
        imported.assignees.set([member])
        untouched = ImportedCard.objects.create(
            board=board,
            created_by=board.owner,
            title="Stays staged",
            position=1,
        )

        response = owner_client.post(
            reverse("boards:imported-cards-transfer", args=[board.pk]),
            {
                "imported_card_ids": [imported.pk],
                "board_list_id": board_list.pk,
            },
            format="json",
        )
        assert response.status_code == 200
        assert response.data["transferred_count"] == 1

        card = Card.objects.get(board=board, title="Imported card")
        assert card.board_list_id == board_list.pk
        assert card.priority == "high"
        assert card.story_point == 5
        assert card.created_by_user_id == board.owner_id
        assert card.card_number == 1
        assert list(card.assignees.values_list("pk", flat=True)) == [
            member.pk
        ]
        # Missing labels are created on transfer.
        label_names = set(
            card.labels.values_list("name", flat=True)
        )
        assert label_names == {"Backend", "New Label"}
        assert CardLabel.objects.filter(board=board).count() == 2
        # Checklist is created.
        checklist = CardChecklist.objects.get(card=card)
        assert list(
            checklist.items.order_by("position").values_list(
                "content", flat=True
            )
        ) == ["Step 1", "Step 2"]
        # Transferred staging row removed, unselected one remains.
        assert not ImportedCard.objects.filter(pk=imported.pk).exists()
        assert ImportedCard.objects.filter(pk=untouched.pk).exists()

    def test_transfer_reuses_existing_label_case_insensitively(
        self, owner_client, board
    ):
        board_list = BoardList.objects.create(
            board=board, name="To Do", position=0
        )
        existing = CardLabel.objects.create(board=board, name="Backend")
        imported = ImportedCard.objects.create(
            board=board,
            created_by=board.owner,
            title="Card",
            label_names=["backend"],
        )
        response = owner_client.post(
            reverse("boards:imported-cards-transfer", args=[board.pk]),
            {
                "imported_card_ids": [imported.pk],
                "board_list_id": board_list.pk,
            },
            format="json",
        )
        assert response.status_code == 200
        card = Card.objects.get(board=board, title="Card")
        assert list(card.labels.values_list("pk", flat=True)) == [existing.pk]
        assert CardLabel.objects.filter(board=board).count() == 1

    def test_transfer_invalid_list_returns_400(self, owner_client, board):
        other_board = BoardFactory()
        other_list = BoardList.objects.create(
            board=other_board, name="Other", position=0
        )
        imported = ImportedCard.objects.create(
            board=board, created_by=board.owner, title="Card"
        )
        response = owner_client.post(
            reverse("boards:imported-cards-transfer", args=[board.pk]),
            {
                "imported_card_ids": [imported.pk],
                "board_list_id": other_list.pk,
            },
            format="json",
        )
        assert response.status_code == 400
        assert "board_list_id" in response.data

    def test_transfer_rejects_foreign_imported_card(
        self, owner_client, board
    ):
        board_list = BoardList.objects.create(
            board=board, name="To Do", position=0
        )
        other_board = BoardFactory()
        foreign = ImportedCard.objects.create(
            board=other_board, created_by=other_board.owner, title="Foreign"
        )
        response = owner_client.post(
            reverse("boards:imported-cards-transfer", args=[board.pk]),
            {
                "imported_card_ids": [foreign.pk],
                "board_list_id": board_list.pk,
            },
            format="json",
        )
        assert response.status_code == 400
        assert "imported_card_ids" in response.data

    def test_member_cannot_transfer(self, api_client, board):
        board_list = BoardList.objects.create(
            board=board, name="To Do", position=0
        )
        imported = ImportedCard.objects.create(
            board=board, created_by=board.owner, title="Card"
        )
        member = UserFactory()
        BoardMemberFactory(board=board, user=member)
        api_client.force_authenticate(user=member)
        response = api_client.post(
            reverse("boards:imported-cards-transfer", args=[board.pk]),
            {
                "imported_card_ids": [imported.pk],
                "board_list_id": board_list.pk,
            },
            format="json",
        )
        assert response.status_code == 403

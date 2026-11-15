from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from boards.models import BoardMember
from boards.tests.factories import (
    create_board,
    create_board_member,
    create_user,
    create_workspace,
)
from retrospectives.models import (
    Retrospective,
    RetrospectiveEntry,
    RetrospectiveList,
    RetrospectiveReaction,
)


class RetrospectiveAPITests(APITestCase):
    def setUp(self):
        self.owner = create_user("09121110001")
        self.admin = create_user("09121110002")
        self.member = create_user("09121110003")
        self.manager = create_user("09121110004")
        self.outsider = create_user("09121110005")
        workspace = create_workspace(self.owner, "Retro workspace")
        self.board = create_board(self.owner, workspace, "Retro board")
        create_board_member(self.board, self.admin, BoardMember.Role.ADMIN)
        create_board_member(self.board, self.member)
        create_board_member(self.board, self.manager)
        self.board_url = reverse(
            "retrospectives:board-retrospectives",
            kwargs={"board_id": self.board.pk},
        )

    def create_retrospective(self, *, user=None, **data):
        self.client.force_authenticate(user=user or self.owner)
        response = self.client.post(self.board_url, data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        return Retrospective.objects.get(pk=response.data["id"])

    def detail_url(self, retrospective):
        return reverse(
            "retrospectives:retrospective-detail",
            kwargs={"retrospective_id": retrospective.pk},
        )

    def lists_url(self, retrospective):
        return reverse(
            "retrospectives:retrospective-lists",
            kwargs={"retrospective_id": retrospective.pk},
        )

    def test_endpoints_require_authentication(self):
        response = self.client.get(self.board_url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_only_admins_create_retro_and_choose_its_visibility(self):
        self.client.force_authenticate(user=self.member)
        denied = self.client.post(self.board_url, {"title": "Sprint retro"}, format="json")
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

        retrospective = self.create_retrospective(
            user=self.admin,
            title="Sprint retro",
            list_manager_ids=[self.manager.pk],
        )
        self.assertEqual(retrospective.sprint_number, self.board.current_sprint_number)
        self.assertEqual(retrospective.sprint_date, self.board.sprint_started_at.date())
        self.assertFalse(retrospective.is_visible)
        self.assertEqual(list(retrospective.list_managers.values_list("pk", flat=True)), [self.manager.pk])

        self.client.force_authenticate(user=self.member)
        self.assertEqual(self.client.get(self.board_url).data, [])
        self.assertEqual(self.client.get(self.detail_url(retrospective)).status_code, status.HTTP_404_NOT_FOUND)

        self.client.force_authenticate(user=self.admin)
        updated = self.client.patch(
            self.detail_url(retrospective), {"is_visible": True}, format="json"
        )
        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.client.force_authenticate(user=self.member)
        self.assertEqual(len(self.client.get(self.board_url).data), 1)

    def test_non_board_user_cannot_access_retrospective(self):
        retrospective = self.create_retrospective(is_visible=True)
        self.client.force_authenticate(user=self.outsider)
        response = self.client.get(self.detail_url(retrospective))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_assigned_member_can_create_and_delete_lists(self):
        retrospective = self.create_retrospective(
            is_visible=True,
            list_manager_ids=[self.manager.pk],
        )
        self.client.force_authenticate(user=self.member)
        denied = self.client.post(self.lists_url(retrospective), {"name": "Good"}, format="json")
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.manager)
        missing_initial_comment = self.client.post(
            self.lists_url(retrospective), {"name": "Missing note"}, format="json"
        )
        self.assertEqual(missing_initial_comment.status_code, status.HTTP_400_BAD_REQUEST)
        created = self.client.post(
            self.lists_url(retrospective),
            {"name": "Went well", "initial_comment": "Keep collaborating."},
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        self.assertEqual(created.data["name"], "Went well")
        created_entry = RetrospectiveEntry.objects.get(retrospective_list_id=created.data["id"])
        self.assertEqual(created_entry.content, "Keep collaborating.")
        self.assertFalse(created_entry.is_anonymous)
        self.assertNotIn("color", created.data)
        duplicate = self.client.post(
            self.lists_url(retrospective),
            {"name": "went well", "initial_comment": "Duplicate."},
            format="json",
        )
        self.assertEqual(duplicate.status_code, status.HTTP_400_BAD_REQUEST)

        list_url = reverse(
            "retrospectives:retrospective-list-detail",
            kwargs={"retrospective_id": retrospective.pk, "list_id": created.data["id"]},
        )
        deleted = self.client.delete(list_url)
        self.assertEqual(deleted.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(RetrospectiveList.objects.filter(pk=created.data["id"]).exists())

    def test_member_comments_wait_for_admin_review(self):
        retrospective = self.create_retrospective(is_visible=True)
        self.client.force_authenticate(user=self.owner)
        list_response = self.client.post(
            self.lists_url(retrospective),
            {"name": "Improve", "initial_comment": "First note"},
            format="json",
        )
        self.assertEqual(list_response.status_code, status.HTTP_201_CREATED)
        list_id = list_response.data["id"]
        initial_entry = RetrospectiveEntry.objects.get(retrospective_list_id=list_id)
        self.assertEqual(initial_entry.status, RetrospectiveEntry.Status.ACCEPTED)
        self.assertEqual(initial_entry.published_by_user, self.owner)
        self.assertIsNotNone(initial_entry.published_at)
        entries_url = reverse(
            "retrospectives:retrospective-entries", kwargs={"list_id": list_id}
        )

        self.client.force_authenticate(user=self.member)
        pending_response = self.client.post(entries_url, {"content": "Add more pairing"}, format="json")
        self.assertEqual(pending_response.status_code, status.HTTP_201_CREATED)
        pending = RetrospectiveEntry.objects.get(pk=pending_response.data["id"])
        self.assertEqual(pending.status, RetrospectiveEntry.Status.PENDING)
        member_view = self.client.get(self.detail_url(retrospective))
        self.assertEqual(
            [entry["content"] for entry in member_view.data["lists"][0]["entries"]],
            ["First note"],
        )

        review_url = reverse(
            "retrospectives:retrospective-entry-review",
            kwargs={"entry_id": pending.pk},
        )
        denied = self.client.post(review_url, {"status": "accepted"}, format="json")
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.admin)
        accepted = self.client.post(review_url, {"status": "accepted"}, format="json")
        self.assertEqual(accepted.status_code, status.HTTP_200_OK)
        self.assertEqual(accepted.data["status"], RetrospectiveEntry.Status.ACCEPTED)
        self.assertEqual(accepted.data["published_by"]["id"], self.admin.pk)
        self.assertIsNotNone(accepted.data["published_at"])

        self.client.force_authenticate(user=self.member)
        rejected_response = self.client.post(
            entries_url, {"content": "Rejected suggestion"}, format="json"
        )
        rejected_entry_id = rejected_response.data["id"]
        self.client.force_authenticate(user=self.admin)
        rejected_review = self.client.post(
            reverse(
                "retrospectives:retrospective-entry-review",
                kwargs={"entry_id": rejected_entry_id},
            ),
            {"status": "rejected"},
            format="json",
        )
        self.assertEqual(rejected_review.status_code, status.HTTP_200_OK)

        admin_comment = self.client.post(
            entries_url, {"content": "Admin comment"}, format="json"
        )
        self.assertEqual(admin_comment.status_code, status.HTTP_201_CREATED)
        self.assertEqual(admin_comment.data["status"], RetrospectiveEntry.Status.ACCEPTED)

        invalid_review = self.client.post(
            reverse(
                "retrospectives:retrospective-entry-review",
                kwargs={"entry_id": pending.pk},
            ),
            {"status": "pending"},
            format="json",
        )
        self.assertEqual(invalid_review.status_code, status.HTTP_400_BAD_REQUEST)

        self.client.force_authenticate(user=self.member)
        member_view = self.client.get(self.detail_url(retrospective))
        visible_entries = member_view.data["lists"][0]["entries"]
        self.assertEqual(len(visible_entries), 3)
        self.assertEqual(
            {entry["content"] for entry in visible_entries},
            {"First note", "Add more pairing", "Admin comment"},
        )

    def test_board_can_have_retrospectives_for_different_sprints(self):
        first = self.create_retrospective(sprint_number=1)
        second = self.create_retrospective(sprint_number=2)
        self.assertNotEqual(first.pk, second.pk)
        self.assertEqual(
            set(Retrospective.objects.filter(board=self.board).values_list("sprint_number", flat=True)),
            {1, 2},
        )

    def test_read_only_published_retrospective_blocks_member_changes(self):
        retrospective = self.create_retrospective(
            is_visible=True,
            is_editable=False,
            list_manager_ids=[self.manager.pk],
        )
        list_item = RetrospectiveList.objects.create(retrospective=retrospective, name="Wins")
        entry = RetrospectiveEntry.objects.create(
            retrospective_list=list_item,
            content="A visible comment",
            created_by_user=self.owner,
            status=RetrospectiveEntry.Status.ACCEPTED,
        )
        entries_url = reverse("retrospectives:retrospective-entries", kwargs={"list_id": list_item.pk})
        reaction_url = reverse("retrospectives:retrospective-entry-reaction", kwargs={"entry_id": entry.pk})
        self.client.force_authenticate(user=self.member)
        self.assertEqual(self.client.get(self.detail_url(retrospective)).status_code, status.HTTP_200_OK)
        self.assertEqual(
            self.client.post(entries_url, {"content": "New comment"}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post(reaction_url, {"reaction": "like"}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.client.force_authenticate(user=self.manager)
        self.assertEqual(
            self.client.post(
                self.lists_url(retrospective),
                {"name": "More", "initial_comment": "Cannot add while read-only"},
                format="json",
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.client.force_authenticate(user=self.admin)
        changed = self.client.patch(
            self.detail_url(retrospective), {"is_editable": True}, format="json"
        )
        self.assertEqual(changed.status_code, status.HTTP_200_OK)
        self.client.force_authenticate(user=self.member)
        self.assertEqual(
            self.client.post(entries_url, {"content": "Now editable"}, format="json").status_code,
            status.HTTP_201_CREATED,
        )

    def test_anonymous_comment_hides_author_and_author_can_delete_own_comment(self):
        retrospective = self.create_retrospective(is_visible=True)
        list_item = RetrospectiveList.objects.create(retrospective=retrospective, name="Ideas")
        entries_url = reverse("retrospectives:retrospective-entries", kwargs={"list_id": list_item.pk})
        self.client.force_authenticate(user=self.member)
        created = self.client.post(
            entries_url,
            {"content": "Anonymous suggestion", "is_anonymous": True},
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        self.assertTrue(created.data["is_anonymous"])
        self.assertIsNone(created.data["created_by"])
        review_url = reverse(
            "retrospectives:retrospective-entry-review",
            kwargs={"entry_id": created.data["id"]},
        )
        self.client.force_authenticate(user=self.admin)
        accepted = self.client.post(review_url, {"status": "accepted"}, format="json")
        self.assertEqual(accepted.status_code, status.HTTP_200_OK)
        self.assertEqual(accepted.data["published_by"]["id"], self.admin.pk)
        self.assertIsNotNone(accepted.data["published_at"])
        delete_url = reverse(
            "retrospectives:retrospective-entry-delete", kwargs={"entry_id": created.data["id"]}
        )
        self.client.force_authenticate(user=self.manager)
        self.assertEqual(self.client.delete(delete_url).status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(user=self.member)
        self.assertEqual(self.client.delete(delete_url).status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(RetrospectiveEntry.objects.filter(pk=created.data["id"]).exists())

    def test_admin_can_reorder_all_comments_in_a_list(self):
        retrospective = self.create_retrospective(is_visible=True)
        list_item = RetrospectiveList.objects.create(retrospective=retrospective, name="Wins")
        first = RetrospectiveEntry.objects.create(
            retrospective_list=list_item, content="First", created_by_user=self.owner,
            status=RetrospectiveEntry.Status.ACCEPTED, position=0,
        )
        second = RetrospectiveEntry.objects.create(
            retrospective_list=list_item, content="Second", created_by_user=self.owner,
            status=RetrospectiveEntry.Status.ACCEPTED, position=1,
        )
        url = reverse("retrospectives:retrospective-entries-reorder", kwargs={"list_id": list_item.pk})
        self.client.force_authenticate(user=self.owner)
        reordered = self.client.post(url, {"entry_ids": [second.pk, first.pk]}, format="json")
        self.assertEqual(reordered.status_code, status.HTTP_200_OK, reordered.data)
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual((second.position, first.position), (0, 1))
        invalid = self.client.post(url, {"entry_ids": [second.pk]}, format="json")
        self.assertEqual(invalid.status_code, status.HTTP_400_BAD_REQUEST)

    def test_board_members_can_toggle_and_remove_reactions(self):
        retrospective = self.create_retrospective(is_visible=True)
        list_item = RetrospectiveList.objects.create(retrospective=retrospective, name="Wins")
        entry = RetrospectiveEntry.objects.create(
            retrospective_list=list_item,
            content="Good release",
            created_by_user=self.owner,
            status=RetrospectiveEntry.Status.ACCEPTED,
        )
        reaction_url = reverse(
            "retrospectives:retrospective-entry-reaction",
            kwargs={"entry_id": entry.pk},
        )

        self.client.force_authenticate(user=self.member)
        liked = self.client.post(reaction_url, {"reaction": "like"}, format="json")
        self.assertEqual(liked.status_code, status.HTTP_200_OK)
        self.assertEqual(liked.data["reaction"], "like")
        invalid = self.client.post(reaction_url, {"reaction": "clap"}, format="json")
        self.assertEqual(invalid.status_code, status.HTTP_400_BAD_REQUEST)
        disliked = self.client.post(reaction_url, {"reaction": "dislike"}, format="json")
        self.assertEqual(disliked.data["reaction"], "dislike")
        self.assertEqual(
            RetrospectiveReaction.objects.filter(entry=entry, user=self.member).count(), 1
        )

        detail = self.client.get(self.detail_url(retrospective))
        self.assertEqual(
            detail.data["lists"][0]["entries"][0]["reactions"],
            {"like": 0, "dislike": 1},
        )
        self.assertEqual(
            detail.data["lists"][0]["entries"][0]["reaction_users"],
            {"like": [], "dislike": []},
        )
        self.client.force_authenticate(user=self.admin)
        admin_detail = self.client.get(self.detail_url(retrospective))
        self.assertEqual(
            admin_detail.data["lists"][0]["entries"][0]["reaction_users"]["dislike"],
            [{"id": self.member.pk, "display_name": self.member.display_name}],
        )
        self.client.force_authenticate(user=self.member)
        removed = self.client.delete(reaction_url)
        self.assertEqual(removed.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(
            RetrospectiveReaction.objects.filter(entry=entry, user=self.member).exists()
        )

    def test_member_cannot_react_to_pending_comment(self):
        retrospective = self.create_retrospective(is_visible=True)
        list_item = RetrospectiveList.objects.create(retrospective=retrospective, name="Ideas")
        entry = RetrospectiveEntry.objects.create(
            retrospective_list=list_item,
            content="Try a new process",
            created_by_user=self.manager,
        )
        reaction_url = reverse(
            "retrospectives:retrospective-entry-reaction",
            kwargs={"entry_id": entry.pk},
        )
        self.client.force_authenticate(user=self.member)
        response = self.client.post(reaction_url, {"reaction": "like"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.client.force_authenticate(user=self.outsider)
        denied = self.client.post(reaction_url, {"reaction": "like"}, format="json")
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

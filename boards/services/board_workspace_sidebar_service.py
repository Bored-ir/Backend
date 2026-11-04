
from django.db.models import Q

from boards.models import Board, Workspace


class BoardWorkspaceSidebarService:
    @staticmethod
    def get_workspace_boards(user, workspace_id):
        """
        Workspace owners can see every board. Other users can see only
        boards they own or belong to.

        Raises Workspace.DoesNotExist if the workspace does not
        exist or the user has no accessible board in the workspace.
        """
        workspace = Workspace.objects.get(id=workspace_id)

        boards = (
            Board.objects
            .filter(workspace=workspace)
            .select_related("workspace", "owner")
            .prefetch_related("favorite_by")
            .order_by("-updated_at", "-id")
        )

        if workspace.owner_id != user.pk:
            boards = boards.filter(
                Q(owner=user) | Q(memberships__user=user)
            ).distinct()
            if not boards.exists():
                raise Workspace.DoesNotExist

        return boards

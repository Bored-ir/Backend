
from boards.models import Board, Workspace


class BoardWorkspaceSidebarService:
    @staticmethod
    def get_workspace_boards(user, workspace_id):
        """
        Return all boards in a workspace only if the authenticated
        user owns that workspace.

        Raises Workspace.DoesNotExist if the workspace does not
        exist or is not owned by the authenticated user.
        """
        workspace = Workspace.objects.get(
            id=workspace_id,
            owner=user,
        )

        boards = (
            Board.objects
            .filter(workspace=workspace)
            .select_related("workspace", "owner")
            .prefetch_related("favorite_by")
            .order_by("-updated_at", "-id")
        )

        return boards

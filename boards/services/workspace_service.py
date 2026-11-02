
from django.db.models import Count, Q
from django.contrib.auth import get_user_model

from boards.models import Workspace


User = get_user_model()


class WorkspaceService:
    @staticmethod
    def get_workspaces(user, search="", sort="recent"):
        workspaces = (
            Workspace.objects
            .filter(owner=user)
            .annotate(board_count=Count("boards"))
        )

        search = search.strip()

        if search:
            workspaces = workspaces.filter(
                Q(name__icontains=search)
                | Q(description__icontains=search)
            )

        if sort == "most_board":
            workspaces = workspaces.order_by(
                "-board_count",
                "-created_at",
                "-id",
            )
        else:
            # Default: most recently created workspace first.
            workspaces = workspaces.order_by(
                "-created_at",
                "-id",
            )

        return workspaces

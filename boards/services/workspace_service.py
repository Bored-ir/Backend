
from django.db.models import Count, Q

from boards.models import Workspace


class WorkspaceService:
    @staticmethod
    def get_workspaces(user, search="", sort="recent"):
        workspaces = (
            Workspace.objects
            .filter(
                Q(owner=user)
                | Q(boards__owner=user)
                | Q(boards__memberships__user=user)
            )
            .annotate(
                board_count=Count(
                    "boards",
                    filter=(
                        Q(owner=user)
                        | Q(boards__owner=user)
                        | Q(boards__memberships__user=user)
                    ),
                    distinct=True,
                )
            )
            .distinct()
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

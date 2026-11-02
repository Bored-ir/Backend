
from collections import OrderedDict

from django.db.models import (
    Case,
    Count,
    F,
    IntegerField,
    OuterRef,
    Q,
    Subquery,
    Value,
    When,
)
from django.db.models.functions import Coalesce

from boards.models import Board, BoardMember


class BoardDashboardService:
    @staticmethod
    def get_dashboard(user, search="", access="all"):
        user_role_query = BoardMember.objects.filter(
            board_id=OuterRef("pk"),
            user_id=user.pk,
        ).values("role")[:1]

        boards = (
            Board.objects
            .filter(
                Q(owner=user) | Q(memberships__user=user)
            )
            .annotate(
                member_count=Count(
                    "memberships__user",
                    distinct=True,
                ),
                owner_membership_count=Count(
                    "memberships",
                    filter=Q(
                        memberships__user_id=F("owner_id")
                    ),
                    distinct=True,
                ),
                user_membership_role=Subquery(user_role_query),
            )
            .annotate(
                total_people_count=(
                    F("member_count")
                    + Case(
                        When(
                            owner_membership_count__gt=0,
                            then=Value(0),
                        ),
                        default=Value(1),
                        output_field=IntegerField(),
                    )
                )
            )
            .select_related("workspace", "owner")
            .distinct()
        )

        if access == "manageable":
            boards = boards.filter(
                Q(owner=user)
                | Q(
                    memberships__user=user,
                    memberships__role=BoardMember.Role.ADMIN,
                )
            )

        search = search.strip()

        if search:
            boards = boards.filter(
                Q(workspace__name__icontains=search)
                | Q(name__icontains=search)
                | Q(description__icontains=search)
            )

        boards = boards.order_by(
            "workspace__name",
            "-updated_at",
            "-id",
        )

        grouped_workspaces = OrderedDict()

        total_board_count = 0

        for board in boards:
            workspace_id = board.workspace_id

            if workspace_id not in grouped_workspaces:
                grouped_workspaces[workspace_id] = {
                    "workspace_name": board.workspace.name,
                    "board_count": 0,
                    "boards": [],
                }

            grouped_workspaces[workspace_id]["boards"].append(board)
            grouped_workspaces[workspace_id]["board_count"] += 1
            total_board_count += 1

        return {
            "total_board_count": total_board_count,
            "workspaces": list(grouped_workspaces.values()),
        }

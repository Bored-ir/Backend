
import logging
from time import perf_counter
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


logger = logging.getLogger(__name__)


class BoardDashboardService:

    @staticmethod
    def get_dashboard(user, search="", access="all"):
        start_time = perf_counter()

        logger.info(
            "Board dashboard started | user_id=%s | access=%s",
            user.pk,
            access,
        )

        try:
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

            result = {
                "total_board_count": total_board_count,
                "workspaces": list(grouped_workspaces.values()),
            }

            duration_ms = (perf_counter() - start_time) * 1000

            logger.info(
                "Board dashboard completed | "
                "user_id=%s | board_count=%s | duration_ms=%.2f",
                user.pk,
                total_board_count,
                duration_ms,
            )

            return result

        except Exception:
            duration_ms = (perf_counter() - start_time) * 1000

            logger.exception(
                "Board dashboard failed | "
                "user_id=%s | duration_ms=%.2f",
                user.pk,
                duration_ms,
            )

            raise

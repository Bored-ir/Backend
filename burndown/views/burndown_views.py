import csv
from io import StringIO

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from boards.models import BoardMember, Card
from ..models import BurndownDailyEntry, BurndownSprintAccess
from ..serializers.burndown_serializers import (
    BurndownAccessSerializer,
    BurndownDailyEntryInputSerializer,
    BurndownDailyEntrySerializer,
    BurndownQuerySerializer,
)
from ..services.burndown_cache import BurndownCache
from ..services.burndown_service import BurndownService


def _filtered_entries(board, sprint_number, params):
    entries = BurndownDailyEntry.objects.filter(board=board, sprint_number=sprint_number)
    if params.get("member_id"):
        entries = entries.filter(member_id=params["member_id"])
    if params.get("date_from"):
        entries = entries.filter(report_date__gte=params["date_from"])
    if params.get("date_to"):
        entries = entries.filter(report_date__lte=params["date_to"])
    return entries.select_related("member").order_by("-report_date", "member__display_name", "id")


def _serialized_entries(board, sprint_number, params):
    return BurndownCache.get_entries(
        board_id=board.pk,
        sprint_number=sprint_number,
        params=params,
        loader=lambda: list(
            BurndownDailyEntrySerializer(
                _filtered_entries(board, sprint_number, params), many=True
            ).data
        ),
    )


def _can_view(access_state, admin):
    return admin or access_state != "disabled"


def _table_response(request, board, sprint_number, params, admin):
    access_state = BurndownService.get_sprint_access_state(board, sprint_number)
    cards = Card.objects.filter(
        board=board, sprint_number=sprint_number, is_archived=False
    )
    stats = cards.aggregate(
        total_cards=Count("id"),
        completed_cards=Count("id", filter=Q(is_completed=True)),
        total_story_points=Sum("story_point"),
        completed_story_points=Sum("story_point", filter=Q(is_completed=True)),
    )
    stats = {key: value or 0 for key, value in stats.items()}
    start_at, end_at, start_date, end_date = BurndownService.get_sprint_period(board, sprint_number)
    today = timezone.localdate()
    day_number = (today - start_date).days + 1
    if today < start_date:
        day_number = 0
    else:
        day_number = min(day_number, board.sprint_duration_days)
    members = list(
        BoardMember.objects.filter(board=board)
        .select_related("user")
        .order_by("user__display_name")
        .values("user_id", "user__display_name")
    )
    if board.owner_id not in {item["user_id"] for item in members}:
        members.insert(0, {"user_id": board.owner_id, "user__display_name": board.owner.display_name})
    return Response({
        "board_id": board.pk,
        "sprint": {
            "number": sprint_number,
            "is_current": sprint_number == board.current_sprint_number,
            "start_date": start_date,
            "end_date": end_date,
            "start_at": start_at,
            "end_at": end_at,
            "duration_days": board.sprint_duration_days,
        },
        "access_state": access_state,
        "can_edit": access_state == "editable" or admin,
        "today": today,
        "day_number": day_number,
        "summary": {
            **stats,
            "remaining_cards": max(stats["total_cards"] - stats["completed_cards"], 0),
            "remaining_story_points": max(stats["total_story_points"] - stats["completed_story_points"], 0),
            "completed_cards_percentage": round(
                stats["completed_cards"] * 100 / stats["total_cards"], 1
            ) if stats["total_cards"] else 0,
            "completed_story_points_percentage": round(
                stats["completed_story_points"] * 100 / stats["total_story_points"], 1
            ) if stats["total_story_points"] else 0,
        },
        "members": [
            {"id": item["user_id"], "display_name": item["user__display_name"]}
            for item in members
        ],
        "cards": list(cards.order_by("position", "id").values(
            "id", "card_number", "title", "story_point", "is_completed"
        )),
        "entries": _serialized_entries(board, sprint_number, params),
    })


@extend_schema(
    tags=["Burndown"],
    summary="Get sprint burndown data",
    parameters=[
        OpenApiParameter("sprint_number", int, required=False, description="Defaults to the board's current sprint."),
        OpenApiParameter("member_id", int, required=False),
        OpenApiParameter("date_from", str, required=False),
        OpenApiParameter("date_to", str, required=False),
    ],
    responses={200: OpenApiResponse(description="Sprint summary, cards, members, and daily contribution rows."), 403: OpenApiResponse(description="Board membership required or burndown disabled.")},
)
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def burndown_board(request, board_id):
    board, member, admin = BurndownService.get_board_context(request.user, board_id)
    if not member:
        return Response({"detail": "You do not have access to this board."}, status=403)

    if request.method == "GET":
        query = BurndownQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        params = query.validated_data
        sprint_number = params.get("sprint_number", board.current_sprint_number)
        access_state = BurndownService.get_sprint_access_state(board, sprint_number)
        if not _can_view(access_state, admin):
            return Response({"detail": "Burndown is disabled for this sprint."}, status=403)
        if params.get("member_id") and not (
            params["member_id"] == board.owner_id
            or BoardMember.objects.filter(board=board, user_id=params["member_id"]).exists()
        ):
            return Response({"member_id": ["Choose a member of this board."]}, status=400)
        return _table_response(request, board, sprint_number, params, admin)

    query_data = {}
    if request.query_params.get("sprint_number") is not None:
        query_data["sprint_number"] = request.query_params["sprint_number"]
    query = BurndownQuerySerializer(data=query_data)
    query.is_valid(raise_exception=True)
    sprint_number = query.validated_data.get("sprint_number", board.current_sprint_number)
    access_state = BurndownService.get_sprint_access_state(board, sprint_number)
    if access_state != "editable" and not admin:
        return Response({"detail": "Burndown is read-only for this sprint."}, status=403)
    serializer = BurndownDailyEntryInputSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    report_date = serializer.validated_data["report_date"]
    _, _, sprint_start, sprint_end = BurndownService.get_sprint_period(board, sprint_number)
    if report_date < sprint_start or report_date > sprint_end:
        return Response({"report_date": ["Date must be within the selected sprint."]}, status=400)
    values = {key: value for key, value in serializer.validated_data.items() if key != "report_date"}
    entry, created = BurndownDailyEntry.objects.update_or_create(
        board=board,
        sprint_number=sprint_number,
        member=request.user,
        report_date=report_date,
        defaults=values,
    )
    transaction.on_commit(
        lambda: BurndownCache.invalidate_entries(
            board_id=board.pk,
            sprint_number=sprint_number,
        )
    )
    return Response(
        BurndownDailyEntrySerializer(entry).data,
        status=201 if created else 200,
    )


@extend_schema(
    methods=["PATCH"],
    tags=["Burndown"],
    summary="Update access for one sprint's burndown",
    description="Changes only the selected board sprint. Other sprint access settings are unaffected.",
    request=BurndownAccessSerializer,
    responses={200: OpenApiResponse(description="Updated access state."), 403: OpenApiResponse(description="Board admin required.")},
)
@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def burndown_access(request, board_id):
    board, member, admin = BurndownService.get_board_context(request.user, board_id)
    if not member:
        return Response({"detail": "You do not have access to this board."}, status=403)
    if not admin:
        return Response({"detail": "Only board admins can change burndown access."}, status=403)
    serializer = BurndownAccessSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    sprint_number = serializer.validated_data["sprint_number"]
    access, _ = BurndownSprintAccess.objects.update_or_create(
        board=board,
        sprint_number=sprint_number,
        defaults={"access_state": serializer.validated_data["access_state"]},
    )
    return Response({
        "board_id": board.pk,
        "sprint_number": access.sprint_number,
        "access_state": access.access_state,
    })


def _safe_csv_text(value):
    value = "" if value is None else str(value)
    return "'" + value if value.startswith(("=", "+", "-", "@", "\t", "\r")) else value


@extend_schema(
    tags=["Burndown"], summary="Export burndown entries as CSV",
    parameters=[
        OpenApiParameter("sprint_number", int, required=False),
        OpenApiParameter("member_id", int, required=False),
        OpenApiParameter("date_from", str, required=False),
        OpenApiParameter("date_to", str, required=False),
    ],
    responses={200: OpenApiResponse(description="UTF-8 CSV file with Date, Member, Estimated, Done, Description columns."), 403: OpenApiResponse(description="Board membership required or burndown disabled.")},
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def burndown_export_csv(request, board_id):
    board, member, admin = BurndownService.get_board_context(request.user, board_id)
    if not member:
        return Response({"detail": "You do not have access to this board."}, status=403)
    query = BurndownQuerySerializer(data=request.query_params)
    query.is_valid(raise_exception=True)
    params = query.validated_data
    sprint_number = params.get("sprint_number", board.current_sprint_number)
    access_state = BurndownService.get_sprint_access_state(board, sprint_number)
    if not _can_view(access_state, admin):
        return Response({"detail": "Burndown is disabled for this sprint."}, status=403)
    if params.get("member_id") and not (
        params["member_id"] == board.owner_id
        or BoardMember.objects.filter(board=board, user_id=params["member_id"]).exists()
    ):
        return Response({"member_id": ["Choose a member of this board."]}, status=400)
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["Date", "Member", "Estimated", "Done", "Description"])
    for entry in _serialized_entries(board, sprint_number, params):
        writer.writerow([
            entry["report_date"],
            _safe_csv_text(entry["member_name"]),
            "" if entry["estimated"] is None else entry["estimated"],
            "" if entry["done"] is None else entry["done"],
            _safe_csv_text(entry["description"]),
        ])
    response = HttpResponse("\ufeff" + output.getvalue(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="burndown-sprint-{sprint_number}.csv"'
    return response

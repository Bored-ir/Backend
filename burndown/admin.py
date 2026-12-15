
from django.contrib import admin
from django.db import transaction

from .models import BurndownChart, BurndownDailyEntry, BurndownDayReport
from .services.burndown_cache import BurndownCache


@admin.register(BurndownChart)
class BurndownChartAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "board",
        "sprint_number",
        "total_story_points",
        "start_date",
        "end_date",
        "created_at",
        "updated_at",
    )
    search_fields = ("board__name",)
    list_filter = ("sprint_number", "start_date", "end_date")
    ordering = ("-created_at",)


@admin.register(BurndownDayReport)
class BurndownDayReportAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "burndown_chart",
        "day_number",
        "report_date",
        "remaining_story_points",
        "goal",
    )
    search_fields = ("burndown_chart__board__name", "description", "goal")
    list_filter = ("report_date",)
    ordering = ("burndown_chart", "day_number", "id")


@admin.register(BurndownDailyEntry)
class BurndownDailyEntryAdmin(admin.ModelAdmin):
    list_display = ("board", "sprint_number", "member", "report_date", "estimated", "done")
    list_filter = ("sprint_number", "report_date")
    search_fields = ("board__name", "member__display_name", "description")
    ordering = ("-report_date", "member__display_name")

    def save_model(self, request, obj, form, change):
        groups = {(obj.board_id, obj.sprint_number)}
        if change:
            old_board = form.initial.get("board")
            old_sprint_number = form.initial.get("sprint_number")
            old_board_id = getattr(old_board, "pk", old_board)
            if old_board_id is not None and old_sprint_number is not None:
                groups.add((int(old_board_id), int(old_sprint_number)))
        super().save_model(request, obj, form, change)
        for board_id, sprint_number in groups:
            transaction.on_commit(
                lambda board_id=board_id, sprint_number=sprint_number: (
                    BurndownCache.invalidate_entries(
                        board_id=board_id,
                        sprint_number=sprint_number,
                    )
                )
            )

    def delete_model(self, request, obj):
        board_id = obj.board_id
        sprint_number = obj.sprint_number
        super().delete_model(request, obj)
        transaction.on_commit(
            lambda: BurndownCache.invalidate_entries(
                board_id=board_id,
                sprint_number=sprint_number,
            )
        )

    def delete_queryset(self, request, queryset):
        groups = set(queryset.values_list("board_id", "sprint_number"))
        super().delete_queryset(request, queryset)
        for board_id, sprint_number in groups:
            transaction.on_commit(
                lambda board_id=board_id, sprint_number=sprint_number: (
                    BurndownCache.invalidate_entries(
                        board_id=board_id,
                        sprint_number=sprint_number,
                    )
                )
            )


from django.contrib import admin

from .models import BurndownChart, BurndownDailyEntry, BurndownDayReport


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

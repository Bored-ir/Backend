from django.conf import settings
from django.db import models


class BurndownSprintAccess(models.Model):
    class AccessState(models.TextChoices):
        DISABLED = "disabled", "Disabled"
        VIEW_ONLY = "view_only", "View only"
        EDITABLE = "editable", "Editable"

    board = models.ForeignKey(
        "boards.Board",
        on_delete=models.CASCADE,
        related_name="burndown_sprint_accesses",
    )
    sprint_number = models.PositiveIntegerField()
    access_state = models.CharField(
        max_length=20,
        choices=AccessState.choices,
        default=AccessState.EDITABLE,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["board", "sprint_number"],
                name="unique_burndown_access_per_sprint",
            )
        ]

    def __str__(self):
        return f"{self.board.name} - Sprint {self.sprint_number} ({self.access_state})"


class BurndownChart(models.Model):
    board = models.ForeignKey(
        "boards.Board",
        on_delete=models.CASCADE,
        related_name="burndown_charts",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="burndown_charts",
    )
    sprint_number = models.PositiveIntegerField()
    total_story_points = models.PositiveIntegerField(default=0)
    start_date = models.DateTimeField(null=True, blank=True)
    end_date = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["board", "user", "sprint_number"],
                name="unique_burndown_chart_per_user_sprint",
            )
        ]

    def __str__(self):
        return (
            f"{self.board.name} - Sprint {self.sprint_number} - "
            f"{self.user}"
        )


class BurndownDayReport(models.Model):
    burndown_chart = models.ForeignKey(
        BurndownChart,
        on_delete=models.CASCADE,
        related_name="daily_reports",
    )
    day_number = models.PositiveIntegerField()
    report_date = models.DateField()
    description = models.TextField(blank=True)
    remaining_story_points = models.PositiveIntegerField()
    goal = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["day_number", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["burndown_chart", "day_number"],
                name="unique_burndown_day_number",
            ),
            models.UniqueConstraint(
                fields=["burndown_chart", "report_date"],
                name="unique_burndown_report_date",
            ),
        ]

    def __str__(self):
        return (
            f"Day {self.day_number} - "
            f"{self.burndown_chart}"
        )


class BurndownDailyEntry(models.Model):
    """A member's editable daily estimate and completion report for a sprint."""

    board = models.ForeignKey(
        "boards.Board", on_delete=models.CASCADE, related_name="burndown_entries"
    )
    sprint_number = models.PositiveIntegerField()
    member = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="burndown_entries"
    )
    report_date = models.DateField()
    estimated = models.PositiveIntegerField(null=True, blank=True)
    done = models.PositiveIntegerField(null=True, blank=True)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-report_date", "member_id", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["board", "sprint_number", "member", "report_date"],
                name="unique_burndown_entry_member_day",
            )
        ]

    def __str__(self):
        return f"{self.board} - Sprint {self.sprint_number} - {self.member} - {self.report_date}"

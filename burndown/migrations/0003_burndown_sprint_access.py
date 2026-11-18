import django.db.models.deletion
from django.db import migrations, models


def copy_legacy_access_per_sprint(apps, schema_editor):
    Board = apps.get_model("boards", "Board")
    Card = apps.get_model("boards", "Card")
    BurndownChart = apps.get_model("burndown", "BurndownChart")
    BurndownDailyEntry = apps.get_model("burndown", "BurndownDailyEntry")
    BurndownSprintAccess = apps.get_model("burndown", "BurndownSprintAccess")

    for board in Board.objects.only(
        "id", "current_sprint_number", "burndown_access"
    ).iterator():
        sprint_numbers = {board.current_sprint_number}
        sprint_numbers.update(
            Card.objects.filter(board_id=board.pk, sprint_number__isnull=False)
            .values_list("sprint_number", flat=True)
            .distinct()
        )
        sprint_numbers.update(
            BurndownChart.objects.filter(board_id=board.pk)
            .values_list("sprint_number", flat=True)
            .distinct()
        )
        sprint_numbers.update(
            BurndownDailyEntry.objects.filter(board_id=board.pk)
            .values_list("sprint_number", flat=True)
            .distinct()
        )
        BurndownSprintAccess.objects.bulk_create([
            BurndownSprintAccess(
                board_id=board.pk,
                sprint_number=sprint_number,
                access_state=board.burndown_access,
            )
            for sprint_number in sprint_numbers
        ])


class Migration(migrations.Migration):
    dependencies = [
        ("boards", "0012_restore_sprint_one_anchor"),
        ("burndown", "0002_daily_entries"),
    ]

    operations = [
        migrations.CreateModel(
            name="BurndownSprintAccess",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("sprint_number", models.PositiveIntegerField()),
                ("access_state", models.CharField(
                    choices=[("disabled", "Disabled"), ("view_only", "View only"), ("editable", "Editable")],
                    default="editable",
                    max_length=20,
                )),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("board", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="burndown_sprint_accesses",
                    to="boards.board",
                )),
            ],
        ),
        migrations.AddConstraint(
            model_name="burndownsprintaccess",
            constraint=models.UniqueConstraint(
                fields=("board", "sprint_number"),
                name="unique_burndown_access_per_sprint",
            ),
        ),
        migrations.RunPython(copy_legacy_access_per_sprint, migrations.RunPython.noop),
    ]

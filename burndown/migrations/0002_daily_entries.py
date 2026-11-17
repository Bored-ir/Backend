import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("boards", "0011_burndown_access_and_card_completion"),
        ("burndown", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="BurndownDailyEntry",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("sprint_number", models.PositiveIntegerField()),
                ("report_date", models.DateField()),
                ("estimated", models.PositiveIntegerField(blank=True, null=True)),
                ("done", models.PositiveIntegerField(blank=True, null=True)),
                ("description", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("board", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="burndown_entries", to="boards.board")),
                ("member", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="burndown_entries", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-report_date", "member_id", "id"]},
        ),
        migrations.AddConstraint(
            model_name="burndowndailyentry",
            constraint=models.UniqueConstraint(
                fields=("board", "sprint_number", "member", "report_date"),
                name="unique_burndown_entry_member_day",
            ),
        ),
    ]

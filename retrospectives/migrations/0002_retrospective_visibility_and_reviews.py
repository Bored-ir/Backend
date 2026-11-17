from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("retrospectives", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="retrospective",
            name="sprint_date",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="retrospective",
            name="is_visible",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="retrospective",
            name="list_managers",
            field=models.ManyToManyField(blank=True, related_name="managed_retrospective_lists", to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name="retrospectiveentry",
            name="status",
            field=models.CharField(choices=[("pending", "Pending"), ("accepted", "Accepted"), ("rejected", "Rejected")], default="pending", max_length=10),
        ),
        migrations.AddConstraint(
            model_name="retrospective",
            constraint=models.UniqueConstraint(fields=("board", "sprint_number"), name="unique_board_sprint_retrospective"),
        ),
    ]

import datetime

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from django.utils import timezone


def create_default_reminders_for_existing_cards(apps, schema_editor):
    Card = apps.get_model("boards", "Card")
    CardReminder = apps.get_model("boards", "CardReminder")
    now = timezone.now()
    cards = Card.objects.filter(
        assignee__isnull=False,
        due_date__gt=now,
        completed_at__isnull=True,
        is_archived=False,
    ).iterator()
    for card in cards:
        has_reminder = CardReminder.objects.filter(
            card_id=card.pk,
            user_id=card.assignee_id,
        ).exists()
        if has_reminder:
            continue
        remind_at = max(card.due_date - datetime.timedelta(days=1), now)
        CardReminder.objects.create(
            card_id=card.pk,
            user_id=card.assignee_id,
            remind_at=remind_at,
            days_before_due=1,
            is_default=True,
            status="pending",
        )


class Migration(migrations.Migration):
    dependencies = [
        ("boards", "0003_workspace_icon_id"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterField(
            model_name="notification",
            name="notification_type",
            field=models.CharField(
                choices=[
                    ("board_invitation", "Board invitation"),
                    ("invitation_accepted", "Board invitation accepted"),
                    ("invitation_rejected", "Board invitation rejected"),
                    ("member_role_changed", "Board member role changed"),
                    ("card_assigned", "Card assigned"),
                    ("card_comment", "New comment on assigned card"),
                    ("card_reminder", "Card deadline reminder"),
                    ("general", "General"),
                ],
                default="general",
                max_length=30,
            ),
        ),
        migrations.AddField(
            model_name="notification",
            name="actor",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="triggered_notifications",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="notification",
            name="card",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="notifications",
                to="boards.card",
            ),
        ),
        migrations.AddField(
            model_name="cardreminder",
            name="days_before_due",
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="cardreminder",
            name="is_default",
            field=models.BooleanField(default=False),
        ),
        migrations.CreateModel(
            name="NotificationPreference",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("card_reminder_days_before", models.PositiveSmallIntegerField(default=1)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "user",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="notification_preferences",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
        ),
        migrations.RunPython(create_default_reminders_for_existing_cards, migrations.RunPython.noop),
    ]

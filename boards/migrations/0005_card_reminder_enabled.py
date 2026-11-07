from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("boards", "0004_notification_events_and_reminder_settings")]

    operations = [
        migrations.AddField(
            model_name="notificationpreference",
            name="card_reminders_enabled",
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name="cardreminder",
            name="is_enabled",
            field=models.BooleanField(default=True),
        ),
    ]

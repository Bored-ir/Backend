from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0003_alter_user_phone_number"),
    ]

    operations = [
        migrations.AddField(
            model_name="profile",
            name="theme",
            field=models.CharField(
                choices=[
                    ("theme_1", "Theme 1"),
                    ("theme_2", "Theme 2"),
                    ("theme_3", "Theme 3"),
                ],
                default="theme_1",
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name="profile",
            name="theme_mode",
            field=models.CharField(
                choices=[("light", "Light"), ("dark", "Dark")],
                default="light",
                max_length=5,
            ),
        ),
    ]

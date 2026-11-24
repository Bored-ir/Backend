from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("boards", "0015_cardattachment"),
    ]

    operations = [
        migrations.AlterField(
            model_name="board",
            name="cover_image_id",
            field=models.PositiveSmallIntegerField(
                blank=True,
                choices=[
                    (1, "Cover 1"),
                    (2, "Cover 2"),
                    (3, "Cover 3"),
                    (4, "Cover 4"),
                    (5, "Cover 5"),
                    (6, "Cover 6"),
                    (7, "Cover 7"),
                    (8, "Cover 8"),
                    (9, "Cover 9"),
                    (10, "Cover 10"),
                    (11, "Cover 11"),
                    (12, "Cover 12"),
                    (13, "Cover 13"),
                    (14, "Cover 14"),
                    (15, "Cover 15"),
                    (16, "Cover 16"),
                    (17, "Cover 17"),
                    (18, "Cover 18"),
                    (19, "Cover 19"),
                    (20, "Cover 20"),
                ],
                help_text="Optional ID of a predefined board cover image.",
                null=True,
            ),
        ),
    ]

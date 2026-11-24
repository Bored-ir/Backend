from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("boards", "0013_remove_board_burndown_access"),
    ]

    operations = [
        migrations.AddField(
            model_name="board",
            name="cover_image_id",
            field=models.PositiveSmallIntegerField(
                blank=True,
                help_text="Optional ID of a predefined board cover image.",
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="cardlabel",
            name="color",
            field=models.CharField(default="#808080", max_length=7),
        ),
    ]

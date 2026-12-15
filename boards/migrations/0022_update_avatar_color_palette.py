import random

import boards.avatar_colors
from django.db import migrations, models


PALETTE = (
    "#FCA5A5", "#86EFAC", "#6EE7B7", "#047857", "#5EEAD4",
    "#0F766E", "#67E8F9", "#0E7490", "#7DD3FC", "#0369A1",
    "#93C5FD", "#1D4ED8", "#A5B4FC", "#4338CA", "#C4B5FD",
    "#7E22CE", "#D8B4FE", "#A21CAF", "#F0ABFC", "#BE185D",
)


def update_avatar_colors(apps, schema_editor):
    Board = apps.get_model("boards", "Board")
    BoardMember = apps.get_model("boards", "BoardMember")
    database = schema_editor.connection.alias

    for board in Board.objects.using(database).all().iterator():
        used_colors = set()
        profiles = [(board, "owner_avatar_color")]
        profiles.extend(
            (member, "avatar_color")
            for member in BoardMember.objects.using(database)
            .filter(board_id=board.pk)
            .iterator()
        )

        for profile, field_name in profiles:
            color = getattr(profile, field_name)
            if color not in PALETTE or color in used_colors:
                available_colors = [
                    candidate for candidate in PALETTE
                    if candidate not in used_colors
                ]
                color = random.choice(available_colors or PALETTE)
                setattr(profile, field_name, color)
                profile.save(update_fields=[field_name], using=database)
            used_colors.add(color)


class Migration(migrations.Migration):

    dependencies = [
        ("boards", "0021_board_avatar_colors"),
    ]

    operations = [
        migrations.RunPython(update_avatar_colors, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="board",
            name="owner_avatar_color",
            field=models.CharField(
                choices=[(color, color) for color in PALETTE],
                default=boards.avatar_colors.random_avatar_color,
                max_length=7,
            ),
        ),
        migrations.AlterField(
            model_name="boardmember",
            name="avatar_color",
            field=models.CharField(
                choices=[(color, color) for color in PALETTE],
                default=boards.avatar_colors.random_avatar_color,
                max_length=7,
            ),
        ),
    ]

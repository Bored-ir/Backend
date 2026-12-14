import random

import boards.avatar_colors
from django.db import migrations, models


PALETTE = (
    "#FCA5A5", "#FDBA74", "#FDE68A", "#D9F99D", "#BBF7D0",
    "#A7F3D0", "#99F6E4", "#A5F3FC", "#BAE6FD", "#BFDBFE",
    "#B91C1C", "#C2410C", "#A16207", "#4D7C0F", "#15803D",
    "#047857", "#0F766E", "#0E7490", "#0369A1", "#1D4ED8",
)


def assign_existing_avatar_colors(apps, schema_editor):
    Board = apps.get_model("boards", "Board")
    BoardMember = apps.get_model("boards", "BoardMember")
    database = schema_editor.connection.alias

    for board in Board.objects.using(database).all().iterator():
        shuffled = list(PALETTE)
        random.shuffle(shuffled)
        board.owner_avatar_color = shuffled[0]
        board.save(update_fields=["owner_avatar_color"], using=database)

        members = BoardMember.objects.using(database).filter(board_id=board.pk)
        for index, member in enumerate(members.iterator()):
            member.avatar_color = shuffled[(index + 1) % len(shuffled)]
            member.save(update_fields=["avatar_color"], using=database)


class Migration(migrations.Migration):

    dependencies = [
        ("boards", "0020_merge_board_background_and_checklist"),
    ]

    operations = [
        migrations.AddField(
            model_name="board",
            name="owner_avatar_color",
            field=models.CharField(
                choices=[(color, color) for color in PALETTE],
                default=boards.avatar_colors.random_avatar_color,
                max_length=7,
            ),
        ),
        migrations.AddField(
            model_name="boardmember",
            name="avatar_color",
            field=models.CharField(
                choices=[(color, color) for color in PALETTE],
                default=boards.avatar_colors.random_avatar_color,
                max_length=7,
            ),
        ),
        migrations.RunPython(
            assign_existing_avatar_colors,
            migrations.RunPython.noop,
        ),
    ]

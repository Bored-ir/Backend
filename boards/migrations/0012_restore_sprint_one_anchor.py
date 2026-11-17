from datetime import timedelta

from django.db import migrations


def _shift_sprint_start(apps, direction):
    Board = apps.get_model("boards", "Board")
    boards = Board.objects.only(
        "id", "current_sprint_number", "sprint_duration_days", "sprint_started_at"
    ).iterator()
    for board in boards:
        sprint_offset = max(board.current_sprint_number - 1, 0)
        if sprint_offset == 0 or board.sprint_duration_days <= 0:
            continue
        board.sprint_started_at += timedelta(
            days=direction * sprint_offset * board.sprint_duration_days
        )
        board.save(update_fields=["sprint_started_at"])


def restore_sprint_one_start(apps, schema_editor):
    _shift_sprint_start(apps, direction=-1)


def restore_current_sprint_start(apps, schema_editor):
    _shift_sprint_start(apps, direction=1)


class Migration(migrations.Migration):
    dependencies = [("boards", "0011_burndown_access_and_card_completion")]

    operations = [
        migrations.RunPython(restore_sprint_one_start, restore_current_sprint_start),
    ]

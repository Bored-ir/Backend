from django.conf import settings
from django.db import migrations, models


def copy_single_assignees_to_many(apps, schema_editor):
    Card = apps.get_model("boards", "Card")
    through = Card.assignees.through
    alias = schema_editor.connection.alias
    rows = (
        Card.objects.using(alias)
        .exclude(assignee_id__isnull=True)
        .values_list("id", "assignee_id")
        .iterator()
    )
    through.objects.using(alias).bulk_create(
        [through(card_id=card_id, user_id=user_id) for card_id, user_id in rows],
        ignore_conflicts=True,
    )


def restore_single_assignees(apps, schema_editor):
    Card = apps.get_model("boards", "Card")
    alias = schema_editor.connection.alias
    through = Card.assignees.through
    first_assignee_by_card = {}
    for card_id, user_id in through.objects.using(alias).order_by("id").values_list(
        "card_id", "user_id"
    ).iterator():
        first_assignee_by_card.setdefault(card_id, user_id)
    for card_id, user_id in first_assignee_by_card.items():
        Card.objects.using(alias).filter(pk=card_id).update(assignee_id=user_id)


class Migration(migrations.Migration):
    dependencies = [
        ("boards", "0008_alter_cardchecklist_options_and_more"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="card",
            name="assignees",
            field=models.ManyToManyField(
                blank=True,
                related_name="assigned_cards_m2m",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.RunPython(
            copy_single_assignees_to_many,
            reverse_code=restore_single_assignees,
        ),
        migrations.RemoveField(
            model_name="card",
            name="assignee",
        ),
        migrations.AlterField(
            model_name="card",
            name="assignees",
            field=models.ManyToManyField(
                blank=True,
                related_name="assigned_cards",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
    ]

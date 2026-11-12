
from django.db import migrations, models
import django.db.models.deletion


def populate_card_data(apps, schema_editor):
    Board = apps.get_model("boards", "Board")
    Card = apps.get_model("boards", "Card")
    CardLabel = apps.get_model("boards", "CardLabel")
    Checklist = apps.get_model("boards", "CardChecklist")

    db = schema_editor.connection.alias

    for board in Board.objects.using(db).all().iterator():
        cards = (
            Card.objects.using(db)
            .filter(board_list__board_id=board.pk)
            .order_by("created_at", "pk")
        )

        number = 0

        for card in cards.iterator():
            number += 1
            card.board_id = board.pk
            card.card_number = number

            card.save(
                using=db,
                update_fields=["board", "card_number"],
            )

            if card.category and card.category.strip():
                label, _ = CardLabel.objects.using(db).get_or_create(
                    board_id=board.pk,
                    name=card.category.strip(),
                )
                card.labels.add(label)

            if card.priority in {"critical", "very_high"}:
                card.priority = "high"
                card.save(using=db, update_fields=["priority"])

            elif card.priority == "very_low":
                card.priority = "low"
                card.save(using=db, update_fields=["priority"])

        board.next_card_number = number + 1
        board.save(using=db, update_fields=["next_card_number"])

        # Keep the earliest checklist and preserve all items
        # when consolidating legacy duplicates.
        for card in cards.iterator():
            checklists = list(
                Checklist.objects.using(db)
                .filter(card_id=card.pk)
                .order_by("pk")
            )

            if len(checklists) > 1:
                keep = checklists[0]

                for duplicate in checklists[1:]:
                    items = duplicate.items.using(db).all()

                    for item in items.iterator():
                        item.checklist_id = keep.pk
                        item.save(
                            using=db,
                            update_fields=["checklist"],
                        )

                    duplicate.delete(using=db)


class Migration(migrations.Migration):

    # Important: Do not wrap this entire migration in one transaction.
    atomic = False

    dependencies = [
        ("boards", "0006_merge_20261107_2134"),
    ]

    operations = [
        migrations.AddField(
            "board",
            "next_card_number",
            models.PositiveIntegerField(default=1),
        ),

        migrations.AddField(
            "card",
            "board",
            models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="cards",
                to="boards.board",
            ),
        ),

        migrations.AddField(
            "card",
            "card_number",
            models.PositiveIntegerField(null=True),
        ),

        migrations.CreateModel(
            name="CardLabel",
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
                ("name", models.CharField(max_length=100)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "board",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="card_labels",
                        to="boards.board",
                    ),
                ),
            ],
            options={"ordering": ["name", "id"]},
        ),

        migrations.AddConstraint(
            "cardlabel",
            models.UniqueConstraint(
                fields=("board", "name"),
                name="unique_card_label_per_board",
            ),
        ),

        migrations.AddField(
            "card",
            "labels",
            models.ManyToManyField(
                blank=True,
                related_name="cards",
                to="boards.cardlabel",
            ),
        ),

        migrations.AddField(
            "checklistitem",
            "story_point",
            models.PositiveIntegerField(blank=True, null=True),
        ),

        migrations.RunPython(
            populate_card_data,
            migrations.RunPython.noop,
        ),

        migrations.AlterField(
            "card",
            "board",
            models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="cards",
                to="boards.board",
            ),
        ),

        migrations.AlterField(
            "card",
            "card_number",
            models.PositiveIntegerField(),
        ),

        migrations.AlterField(
            "card",
            "priority",
            models.CharField(
                choices=[
                    ("high", "High"),
                    ("medium", "Medium"),
                    ("low", "Low"),
                ],
                default="medium",
                max_length=10,
            ),
        ),

        migrations.AddConstraint(
            "card",
            models.UniqueConstraint(
                fields=("board", "card_number"),
                name="unique_card_number_per_board",
            ),
        ),

        migrations.AlterField(
            "cardchecklist",
            "card",
            models.OneToOneField(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="checklist",
                to="boards.card",
            ),
        ),

        migrations.RemoveField(
            "card",
            "category",
        ),
    ]

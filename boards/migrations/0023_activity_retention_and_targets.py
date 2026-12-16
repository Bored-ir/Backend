from django.db import migrations, models
import django.db.models.deletion
from django.db.models import F


def populate_identifiers(apps, schema_editor):
    apps.get_model("boards", "BoardActivity").objects.update(board_identifier=F("board_id"))
    apps.get_model("boards", "CardActivity").objects.update(card_identifier=F("card_id"))


class Migration(migrations.Migration):
    dependencies = [("boards", "0022_update_avatar_color_palette")]

    operations = [
        migrations.AddField("boardactivity", "board_identifier", models.PositiveBigIntegerField(blank=True, null=True)),
        migrations.AddField("boardactivity", "target_type", models.CharField(blank=True, max_length=32)),
        migrations.AddField("boardactivity", "target_id", models.PositiveBigIntegerField(blank=True, null=True)),
        migrations.AddField("cardactivity", "card_identifier", models.PositiveBigIntegerField(blank=True, null=True)),
        migrations.RunPython(populate_identifiers, migrations.RunPython.noop),
        migrations.AlterField("boardactivity", "board", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="activities", to="boards.board")),
        migrations.AlterField("cardactivity", "card", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="activities", to="boards.card")),
    ]

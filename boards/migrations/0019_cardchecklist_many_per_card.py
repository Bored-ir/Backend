from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("boards", "0018_board_is_public"),
    ]

    operations = [
        migrations.AlterField(
            model_name="cardchecklist",
            name="card",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="checklists",
                to="boards.card",
            ),
        ),
    ]

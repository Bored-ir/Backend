from django.db import migrations, models

import boards.models


class Migration(migrations.Migration):

    dependencies = [
        ("boards", "0017_merge_20261124_1824"),
    ]

    operations = [
        migrations.AddField(
            model_name="board",
            name="background_image",
            field=models.ImageField(
                blank=True,
                help_text="Optional uploaded board background image.",
                null=True,
                upload_to=boards.models.board_background_upload_to,
            ),
        ),
    ]

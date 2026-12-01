from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("boards", "0017_merge_20261124_1824"),
    ]

    operations = [
        migrations.AddField(
            model_name="board",
            name="is_public",
            field=models.BooleanField(
                default=False,
                help_text=(
                    "Public boards are visible to authenticated users "
                    "without board membership."
                ),
            ),
        ),
    ]

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("retrospectives", "0004_remove_retrospectivelist_color_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="retrospectiveentry",
            name="is_visible",
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name="retrospectiveentry",
            name="is_initial",
            field=models.BooleanField(default=False),
        ),
    ]

import django.core.serializers.json
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("boards", "0023_activity_retention_and_targets")]

    operations = [
        migrations.AddField(
            model_name=model,
            name="details",
            field=models.JSONField(blank=True, default=dict, encoder=django.core.serializers.json.DjangoJSONEncoder),
        )
        for model in ("boardactivity", "cardactivity")
    ]

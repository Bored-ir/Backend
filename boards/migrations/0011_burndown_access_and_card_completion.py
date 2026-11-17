from django.db import migrations, models


def copy_completed_state(apps, schema_editor):
    Card = apps.get_model("boards", "Card")
    Card.objects.filter(completed_at__isnull=False).update(is_completed=True)


class Migration(migrations.Migration):
    dependencies = [("boards", "0010_remove_boardlist_list_type")]

    operations = [
        migrations.AddField(
            model_name="board",
            name="burndown_access",
            field=models.CharField(
                choices=[("disabled", "Disabled"), ("view_only", "View only"), ("editable", "Editable")],
                default="editable",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="card",
            name="is_completed",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(copy_completed_state, migrations.RunPython.noop),
    ]

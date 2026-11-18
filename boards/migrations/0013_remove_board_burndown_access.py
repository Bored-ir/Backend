from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("boards", "0012_restore_sprint_one_anchor"),
        ("burndown", "0003_burndown_sprint_access"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="board",
            name="burndown_access",
        ),
    ]

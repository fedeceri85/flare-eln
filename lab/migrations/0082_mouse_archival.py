from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("lab", "0081_procedure_cancellation"),
    ]

    operations = [
        migrations.AddField(
            model_name="mouse",
            name="archived_at",
            field=models.DateTimeField(blank=True, db_index=True, editable=False, null=True),
        ),
        migrations.AlterModelOptions(
            name="mouse",
            options={
                "base_manager_name": "all_objects",
                "default_manager_name": "objects",
                "verbose_name": "Mouse",
                "verbose_name_plural": "Mice",
            },
        ),
        migrations.AlterModelManagers(
            name="mouse",
            managers=[
                ("objects", models.Manager()),
                ("all_objects", models.Manager()),
            ],
        ),
    ]

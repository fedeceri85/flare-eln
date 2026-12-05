from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("lab", "0082_mouse_archival"),
    ]

    operations = [
        migrations.AddField(
            model_name="historyevent",
            name="animal_identities",
            field=models.ManyToManyField(
                blank=True,
                related_name="history_events",
                to="lab.sharedanimalidentity",
            ),
        ),
    ]

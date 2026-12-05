from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("lab", "0095_protocol_licence_data"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="protocol",
            name="unique_protocol_number_per_licence",
        ),
        migrations.RemoveField(
            model_name="protocol",
            name="licence_reference",
        ),
        migrations.AddConstraint(
            model_name="protocol",
            constraint=models.UniqueConstraint(fields=("licence", "protocol_number"), name="unique_protocol_number_per_licence"),
        ),
    ]

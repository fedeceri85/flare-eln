from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("lab", "0091_services_permission")]

    operations = [
        migrations.AlterField(
            model_name="recordingfield",
            name="data_type",
            field=models.CharField(
                choices=[
                    ("text", "Text"),
                    ("integer", "Integer"),
                    ("float", "Float"),
                    ("date", "Date"),
                    ("boolean", "Boolean"),
                    ("choice", "Choice"),
                    ("user_or_text", "User or text"),
                    ("user_fullname_or_text", "User (full name) or text"),
                ],
                max_length=30,
            ),
        ),
    ]

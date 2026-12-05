from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("lab", "0086_userappearance_hex_colour")]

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
                ],
                max_length=20,
            ),
        ),
    ]

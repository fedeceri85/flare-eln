from django.core.validators import MinLengthValidator
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("lab", "0087_recordingfield_user_or_text")]

    operations = [
        migrations.AlterField(
            model_name="mouse",
            name="mouse_id",
            field=models.CharField(
                max_length=100,
                primary_key=True,
                serialize=False,
                validators=[
                    MinLengthValidator(
                        3,
                        message="Animal IDs must contain at least 3 characters.",
                    ),
                ],
            ),
        ),
    ]

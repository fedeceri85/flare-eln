from django.db import migrations, models
import django.core.validators
import lab.user_display


NAMED_COLOURS = {
    "blue": "#dbeafe",
    "teal": "#ccfbf1",
    "green": "#dcfce7",
    "olive": "#ecfccb",
    "amber": "#fef3c7",
    "orange": "#ffedd5",
    "red": "#fee2e2",
    "rose": "#fce7f3",
    "purple": "#f3e8ff",
    "indigo": "#e0e7ff",
}


def convert_named_colours(apps, schema_editor):
    UserAppearance = apps.get_model("lab", "UserAppearance")
    for name, colour in NAMED_COLOURS.items():
        UserAppearance.objects.filter(colour=name).update(colour=colour)


class Migration(migrations.Migration):
    dependencies = [("lab", "0085_userappearance")]

    operations = [
        migrations.RunPython(convert_named_colours, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="userappearance",
            name="colour",
            field=models.CharField(
                default=lab.user_display.random_user_colour,
                max_length=7,
                validators=[django.core.validators.RegexValidator(
                    "^#[0-9a-fA-F]{6}$", "Choose a valid colour.",
                )],
                verbose_name="User tag colour",
            ),
        ),
    ]

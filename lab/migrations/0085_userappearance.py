from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import lab.user_display


COLOURS = [
    "blue", "teal", "green", "olive", "amber",
    "orange", "red", "rose", "purple", "indigo",
]


def create_existing_appearances(apps, schema_editor):
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    UserAppearance = apps.get_model("lab", "UserAppearance")
    UserAppearance.objects.bulk_create(
        [
            UserAppearance(user_id=user_id, colour=COLOURS[(user_id * 7) % len(COLOURS)])
            for user_id in User.objects.values_list("pk", flat=True)
        ],
        ignore_conflicts=True,
    )


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("lab", "0084_roles_and_membership"),
    ]

    operations = [
        migrations.CreateModel(
            name="UserAppearance",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("colour", models.CharField(
                    choices=[
                        ("blue", "Blue"), ("teal", "Teal"), ("green", "Green"),
                        ("olive", "Olive"), ("amber", "Amber"), ("orange", "Orange"),
                        ("red", "Red"), ("rose", "Rose"), ("purple", "Purple"),
                        ("indigo", "Indigo"),
                    ],
                    default=lab.user_display.random_user_colour,
                    max_length=12,
                    verbose_name="User tag colour",
                )),
                ("user", models.OneToOneField(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="appearance",
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
        ),
        migrations.RunPython(create_existing_appearances, migrations.RunPython.noop),
    ]

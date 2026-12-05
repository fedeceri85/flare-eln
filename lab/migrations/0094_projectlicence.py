import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("lab", "0093_protocol_licence_optional"),
    ]

    operations = [
        migrations.CreateModel(
            name="ProjectLicence",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("reference", models.CharField(max_length=100, unique=True)),
                ("title", models.CharField(blank=True, max_length=200)),
                ("expiry_date", models.DateField(blank=True, null=True)),
                ("active", models.BooleanField(default=True, help_text="Inactive licences keep their animals and history but are read-only.")),
                ("manager", models.ForeignKey(blank=True, help_text="The lab manager responsible for this licence.", null=True, on_delete=django.db.models.deletion.PROTECT, related_name="managed_licences", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "verbose_name": "Project licence",
                "verbose_name_plural": "Project licences",
                "ordering": ["reference"],
            },
        ),
        migrations.AddField(
            model_name="protocol",
            name="licence",
            field=models.ForeignKey(blank=True, help_text="Leave empty for a protocol without regulated procedures that applies to every licence.", null=True, on_delete=django.db.models.deletion.PROTECT, related_name="protocols", to="lab.projectlicence"),
        ),
    ]

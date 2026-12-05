"""Register every active researcher, lab manager and administrator on every
existing project licence, so access is unchanged on deploy. Lab managers and
administrators then remove licences people do not work under."""

from django.db import migrations
from django.db.models import Q

ROLE_CODENAMES = ("role_researcher", "role_lab_manager", "role_administrator")


def register_researchers(apps, schema_editor):
    User = apps.get_model("auth", "User")
    ProjectLicence = apps.get_model("lab", "ProjectLicence")
    users = list(
        User.objects.filter(is_active=True).filter(
            Q(is_superuser=True)
            | Q(user_permissions__codename__in=ROLE_CODENAMES)
            | Q(groups__permissions__codename__in=ROLE_CODENAMES)
        ).distinct()
    )
    for licence in ProjectLicence.objects.all():
        licence.members.add(*users)


class Migration(migrations.Migration):

    dependencies = [
        ("lab", "0097_projectlicence_members"),
    ]

    operations = [
        migrations.RunPython(register_researchers, migrations.RunPython.noop),
    ]

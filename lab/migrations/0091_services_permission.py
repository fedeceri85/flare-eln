from django.conf import settings
from django.db import migrations


SERVICES_GROUP = "Services users"


def grant_services_to_existing_users(apps, schema_editor):
    """Services used to be open to everyone, so every existing account keeps it."""
    ContentType = apps.get_model("contenttypes", "ContentType")
    Permission = apps.get_model("auth", "Permission")
    Group = apps.get_model("auth", "Group")
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))

    content_type, _ = ContentType.objects.get_or_create(
        app_label="lab", model="workspacesettings",
    )
    permission, _ = Permission.objects.get_or_create(
        content_type=content_type,
        codename="use_services",
        defaults={"name": "Can use Services"},
    )
    group, _ = Group.objects.get_or_create(name=SERVICES_GROUP)
    group.permissions.add(permission)
    group.user_set.add(*User.objects.filter(is_superuser=False))


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("lab", "0090_project_owner"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="workspacesettings",
            options={
                "permissions": [
                    ("role_read_only", "Has the Read-only role"),
                    ("role_researcher", "Has the Researcher role"),
                    ("role_lab_manager", "Has the Lab Manager role"),
                    ("role_administrator", "Has the Administrator role"),
                    ("manage_user_access", "Can manage FLARE user access"),
                    ("manage_lines_crossings", "Can manage lines and crossings"),
                    ("use_services", "Can use Services"),
                ],
                "verbose_name": "Workspace Settings",
                "verbose_name_plural": "Workspace Settings",
            },
        ),
        migrations.RunPython(grant_services_to_existing_users, migrations.RunPython.noop),
    ]

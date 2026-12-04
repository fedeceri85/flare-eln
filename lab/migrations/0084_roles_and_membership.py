from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


ROLE_PERMISSIONS = {
    "Read-only": ("role_read_only", "Has the Read-only role"),
    "Researchers": ("role_researcher", "Has the Researcher role"),
    "Lab Managers": ("role_lab_manager", "Has the Lab Manager role"),
    "Administrators": ("role_administrator", "Has the Administrator role"),
}


def seed_roles(apps, schema_editor):
    ContentType = apps.get_model("contenttypes", "ContentType")
    Permission = apps.get_model("auth", "Permission")
    Group = apps.get_model("auth", "Group")
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    Project = apps.get_model("lab", "Project")

    content_type, _ = ContentType.objects.get_or_create(
        app_label="lab", model="workspacesettings",
    )
    permissions = {}
    for codename, name in [
        *ROLE_PERMISSIONS.values(),
        ("manage_user_access", "Can manage FLARE user access"),
        ("manage_lines_crossings", "Can manage lines and crossings"),
    ]:
        permission, _ = Permission.objects.get_or_create(
            content_type=content_type,
            codename=codename,
            defaults={"name": name},
        )
        permissions[codename] = permission

    groups = {}
    for group_name, (codename, _) in ROLE_PERMISSIONS.items():
        group, _ = Group.objects.get_or_create(name=group_name)
        group.permissions.add(permissions[codename])
        groups[group_name] = group
    groups["Administrators"].permissions.add(permissions["manage_user_access"])
    line_group, _ = Group.objects.get_or_create(name="Lines and Crossings Managers")
    line_group.permissions.add(permissions["manage_lines_crossings"])

    researchers = []
    for user in User.objects.filter(is_active=True).iterator():
        if user.is_superuser:
            continue
        group = groups["Lab Managers"] if user.is_staff else groups["Researchers"]
        user.groups.add(group)
        if not user.is_staff:
            researchers.append(user.pk)

    if researchers:
        through = Project.members.through
        project_ids = list(Project.objects.values_list("pk", flat=True))
        through.objects.bulk_create(
            [
                through(project_id=project_id, user_id=user_id)
                for project_id in project_ids
                for user_id in researchers
            ],
            ignore_conflicts=True,
        )


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("lab", "0083_historyevent_animal_identities"),
    ]

    operations = [
        migrations.AddField(
            model_name="procedure",
            name="performed_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="performed_procedures",
                to=settings.AUTH_USER_MODEL,
                verbose_name="Performed by",
            ),
        ),
        migrations.AddField(
            model_name="project",
            name="created_by",
            field=models.ForeignKey(
                blank=True,
                editable=False,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="created_projects",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="project",
            name="members",
            field=models.ManyToManyField(
                blank=True,
                related_name="projects",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="experiment",
            name="created_by",
            field=models.ForeignKey(
                blank=True,
                editable=False,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="created_experiments",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="experiment",
            name="members",
            field=models.ManyToManyField(
                blank=True,
                related_name="experiments",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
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
                ],
                "verbose_name": "Workspace Settings",
                "verbose_name_plural": "Workspace Settings",
            },
        ),
        migrations.RunPython(seed_roles, migrations.RunPython.noop),
    ]

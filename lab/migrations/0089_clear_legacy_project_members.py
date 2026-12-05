from django.db import migrations


def clear_legacy_project_members(apps, schema_editor):
    Project = apps.get_model("lab", "Project")
    through = Project.members.through
    legacy_project_ids = Project.objects.filter(
        created_by__isnull=True,
    ).values_list("pk", flat=True)
    through.objects.filter(project_id__in=legacy_project_ids).delete()


class Migration(migrations.Migration):
    dependencies = [("lab", "0088_mouse_id_min_length")]

    operations = [
        migrations.RunPython(
            clear_legacy_project_members,
            migrations.RunPython.noop,
        ),
    ]

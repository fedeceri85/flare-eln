from django.conf import settings
from django.db import migrations


def seed_ai_group(apps, schema_editor):
    ContentType = apps.get_model("contenttypes", "ContentType")
    Permission = apps.get_model("auth", "Permission")
    Group = apps.get_model("auth", "Group")

    content_type, _ = ContentType.objects.get_or_create(
        app_label="flare_ai", model="aiprovidersettings",
    )
    use_permission, _ = Permission.objects.get_or_create(
        content_type=content_type,
        codename="use_assistant",
        defaults={"name": "Can use the AI assistant"},
    )
    Permission.objects.get_or_create(
        content_type=content_type,
        codename="configure_assistant",
        defaults={"name": "Can configure the AI assistant"},
    )
    group_name = getattr(settings, "FLARE_AI_GROUP_NAME", "FLARE AI users").strip()
    if group_name:
        group, _ = Group.objects.get_or_create(name=group_name)
        group.permissions.add(use_permission)


class Migration(migrations.Migration):
    dependencies = [("flare_ai", "0001_initial")]

    operations = [
        migrations.AlterModelOptions(
            name="aiprovidersettings",
            options={
                "permissions": [
                    ("use_assistant", "Can use the AI assistant"),
                    ("configure_assistant", "Can configure the AI assistant"),
                ],
                "verbose_name": "AI Provider Settings",
                "verbose_name_plural": "AI Provider Settings",
            },
        ),
        migrations.RunPython(seed_ai_group, migrations.RunPython.noop),
    ]

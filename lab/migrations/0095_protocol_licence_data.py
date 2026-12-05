"""Create one ProjectLicence per licence reference already used by protocols
and link the protocols to it. Blank references stay licence-independent."""

from django.db import migrations


def link_protocols_to_licences(apps, schema_editor):
    Protocol = apps.get_model("lab", "Protocol")
    ProjectLicence = apps.get_model("lab", "ProjectLicence")
    for protocol in Protocol.objects.filter(licence__isnull=True):
        reference = (protocol.licence_reference or "").strip()
        if not reference:
            continue
        licence, _ = ProjectLicence.objects.get_or_create(reference=reference)
        protocol.licence = licence
        protocol.save(update_fields=["licence"])


class Migration(migrations.Migration):

    dependencies = [
        ("lab", "0094_projectlicence"),
    ]

    operations = [
        migrations.RunPython(link_protocols_to_licences, migrations.RunPython.noop),
    ]

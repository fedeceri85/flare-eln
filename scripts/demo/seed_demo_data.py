"""Fill a throwaway database with fictional records for README screenshots.

Every person, animal, licence and file path below is made up.

Usage (from the project root):

    DB_NAME=flare_demo python manage.py migrate --noinput
    DB_NAME=flare_demo python scripts/demo/seed_demo_data.py

The script refuses to run unless the database name contains "demo", and it
can be re-run: it clears its own tables first.
"""

import os
import random
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "labdb.settings")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402
from django.db import transaction  # noqa: E402

from lab.forms.user_access import ROLE_GROUP_NAMES, group_for_permission  # noqa: E402
from lab.access import CORE_ROLES  # noqa: E402
from lab.models import (  # noqa: E402
    Experiment, Mouse, MouseGenotype, MouseLine, Procedure, ProcedureType,
    Project, ProjectLicence, Protocol, Recording, RecordingType, Species, UserAppearance,
    resolve_crossing,
)

DEMO_PASSWORD = "flare-demo-password"
TODAY = date(2026, 12, 4)
rng = random.Random(42)

if "demo" not in settings.DATABASES["default"]["NAME"]:
    sys.exit("Refusing to run: DB_NAME must contain 'demo' (this script deletes data).")

User = get_user_model()

PEOPLE = [
    # username, first, last, role, colour
    ("sara", "Sara", "Costa", "administrator", "#e0e7ff"),
    ("maya", "Maya", "Chen", "lab_manager", "#ccfbf1"),
    ("tom", "Tom", "Okafor", "researcher", "#fef3c7"),
    ("priya", "Priya", "Raman", "researcher", "#fce7f3"),
    ("lukas", "Lukas", "Weber", "researcher", "#dcfce7"),
    ("ines", "Inés", "Navarro", "read_only", "#ffedd5"),
]


def reset():
    Recording.objects.all().delete()
    Experiment.objects.all().delete()
    Project.objects.filter(is_service=False).delete()
    Procedure.all_objects.all().delete()
    MouseGenotype.objects.all().delete()
    Mouse.all_objects.all().delete()
    ProcedureType.objects.all().delete()
    Protocol.objects.all().delete()
    # Licence managers are protected, so clear them before deleting the people.
    ProjectLicence.objects.update(manager=None)
    User.objects.filter(username__in=[p[0] for p in PEOPLE] + ["demo"]).delete()


def make_users():
    users = {}
    for username, first, last, role, colour in PEOPLE:
        user = User.objects.create_user(
            username=username, first_name=first, last_name=last,
            email=f"{username}@example.org", password=DEMO_PASSWORD,
        )
        user.groups.clear()
        user.groups.add(group_for_permission(CORE_ROLES[role], ROLE_GROUP_NAMES[role]))
        UserAppearance.objects.update_or_create(user=user, defaults={"colour": colour})
        users[username] = user
    User.objects.create_superuser(username="demo", password=DEMO_PASSWORD, email="demo@example.org")
    return users


def make_genetics():
    mouse = Species.objects.get(name="Mouse")
    lines = {
        name: MouseLine.objects.get_or_create(species=mouse, name=name, defaults={"is_wild_type": wt})[0]
        for name, wt in [
            ("C57BL/6J", True), ("Otof-flox", False), ("Myo15-Cre", False),
            ("Ai95 (GCaMP6f)", False), ("Tmc1-KO", False),
        ]
    }
    crossings = {
        "otof": resolve_crossing(mouse, [lines["Myo15-Cre"], lines["Otof-flox"]])[0],
        "gcamp": resolve_crossing(mouse, [lines["Myo15-Cre"], lines["Ai95 (GCaMP6f)"]])[0],
        "tmc1": resolve_crossing(mouse, [lines["Tmc1-KO"]])[0],
        "wt": resolve_crossing(mouse, [lines["C57BL/6J"]])[0],
    }
    return lines, crossings


GENOTYPES = {
    "otof": [("Myo15-Cre", ["cre", "wt"]), ("Otof-flox", ["hom", "het", "wt"])],
    "gcamp": [("Myo15-Cre", ["cre", "wt"]), ("Ai95 (GCaMP6f)", ["het", "hom"])],
    "tmc1": [("Tmc1-KO", ["hom", "het", "wt"])],
    "wt": [("C57BL/6J", ["wt"])],
}


def make_animals(users, lines, crossings, protocols):
    breeders = [users["maya"], users["tom"], users["priya"]]
    animals = []
    plan = [
        ("OTF", "otof", protocols["hearing"], 14, date(2026, 9, 18)),
        ("GC6", "gcamp", protocols["hearing"], 10, date(2026, 10, 9)),
        ("TMC", "tmc1", protocols["breeding"], 10, date(2026, 10, 30)),
        ("B6J", "wt", protocols["breeding"], 6, date(2026, 8, 21)),
    ]
    serial = 410
    for prefix, crossing_key, protocol, count, dob in plan:
        litter = f"{prefix}-L{rng.randint(10, 40)}"
        for index in range(count):
            serial += 1
            if index and index % 6 == 0:
                dob = dob + timedelta(days=rng.choice([7, 14, 21]))
                litter = f"{prefix}-L{rng.randint(10, 40)}"
            animal = Mouse.objects.create(
                mouse_id=f"{prefix}-{serial:04d}",
                protocol=protocol,
                crossing_definition=crossings[crossing_key],
                sex=rng.choice(["M", "F"]),
                date_of_birth=dob,
                date_added=dob + timedelta(days=rng.randint(10, 18)),
                added_by=rng.choice(breeders),
                marking_type="ear_clip",
                tattoo=rng.choice(["R", "L", "RL", "RR", "LL", "0"]) + str(index + 1),
                breeding_pair=litter,
                severity="Mild" if protocol.max_severity == "Mild" else rng.choice(["Mild", "Moderate"]),
                protocol_start_date=dob + timedelta(days=21),
                status="Deceased" if rng.random() < 0.12 else "Alive",
                notes=rng.choice(["", "", "", "Healthy, good weight.", "Slight overgrowth of incisors, trimmed."]),
            )
            Mouse.all_objects.filter(pk=animal.pk).update(id_status=Mouse.ID_ASSIGNED)
            for line_name, options in GENOTYPES[crossing_key]:
                MouseGenotype.objects.create(mouse=animal, mouse_line=lines[line_name], zygosity=rng.choice(options))
            animals.append(animal)
    return animals


def make_procedures(users, animals):
    types = {
        name: ProcedureType.objects.create(name=name, description=desc)
        for name, desc in [
            ("Ear biopsy", "Ear tissue for genotyping"),
            ("ABR recording", "Auditory brainstem response under anaesthesia"),
            ("Round-window AAV injection", "Unilateral cochlear injection"),
            ("Two-photon imaging", "In vivo cochlear imaging"),
        ]
    }
    staff = [users["maya"], users["tom"], users["priya"], users["lukas"]]
    for animal in animals:
        Procedure.objects.create(
            mouse=animal, procedure_type=types["Ear biopsy"], performed_by=rng.choice(staff),
            date=animal.date_of_birth + timedelta(days=rng.randint(10, 14)),
        )
        if animal.mouse_id.startswith("OTF") and rng.random() < 0.7:
            Procedure.objects.create(
                mouse=animal, procedure_type=types["Round-window AAV injection"], performed_by=users["priya"],
                date=animal.date_of_birth + timedelta(days=rng.randint(28, 35)), notes="AAV-Otof dual vector, right ear.",
            )
        if animal.mouse_id[:3] in {"OTF", "TMC"} and rng.random() < 0.6:
            Procedure.objects.create(
                mouse=animal, procedure_type=types["ABR recording"], performed_by=rng.choice([users["priya"], users["lukas"]]),
                date=min(TODAY, animal.date_of_birth + timedelta(days=rng.randint(30, 60))),
            )
        if animal.mouse_id.startswith("GC6") and rng.random() < 0.6:
            Procedure.objects.create(
                mouse=animal, procedure_type=types["Two-photon imaging"], performed_by=users["tom"],
                date=min(TODAY, animal.date_of_birth + timedelta(days=rng.randint(8, 12))),
            )


def make_projects(users, animals):
    abr = RecordingType.objects.get(slug="abr")
    imaging = RecordingType.objects.get(slug="imaging")

    def project(name, owner, members, description, start, active=True):
        item = Project.objects.create(
            name=name, description=description, start_date=start, active=active, created_by=owner,
        )
        item.members.set([owner, *members])
        return item

    otof = project("Otoferlin gene therapy", users["priya"], [users["lukas"], users["maya"]],
                   "Dual-AAV Otof restoration in hair-cell-specific knockouts.", date(2026, 9, 1))
    imaging_project = project("Hair-cell calcium imaging", users["tom"], [users["priya"]],
                              "In vivo GCaMP6f imaging of developing inner hair cells.", date(2026, 10, 1))
    project("Noise-induced hearing loss", users["lukas"], [users["maya"]],
            "Threshold shifts after moderate noise exposure.", date(2026, 11, 10))
    project("Ageing cohort (C57BL/6J)", users["maya"], [],
            "Longitudinal ABR in wild-type controls.", date(2025, 3, 1), active=False)

    abr_experiment = Experiment.objects.create(
        project=otof, name="ABR after AAV-Otof", recording_type=abr, created_by=users["priya"],
        start_date=date(2026, 10, 20), description="Click and tone thresholds 2-6 weeks after injection.",
    )
    Experiment.objects.create(
        project=otof, name="Baseline ABR, untreated", recording_type=abr, created_by=users["lukas"],
        start_date=date(2026, 10, 15),
    )
    imaging_experiment = Experiment.objects.create(
        project=imaging_project, name="P8-P12 spontaneous activity", recording_type=imaging,
        created_by=users["tom"], start_date=date(2026, 10, 18),
    )

    for animal in [a for a in animals if a.mouse_id.startswith("OTF")][:10]:
        treated = rng.random() < 0.6
        base = 35 if treated else 85
        recording = Recording.objects.create(
            experiment=abr_experiment, recording_type=abr, owner=rng.choice([users["priya"], users["lukas"]]),
            recording_date=animal.date_of_birth + timedelta(days=rng.randint(45, 70)),
            data_paths=[f"/data/abr/2026/{animal.mouse_id}"],
            notes="Treated ear" if treated else "Contralateral (untreated)",
            values={
                "anaesthetic": "Ketamine/xylazine",
                "click_threshold_db": base + rng.randint(-5, 10),
                **{key: base + rng.randint(-5, 20) for key in (
                    "threshold_6khz_db", "threshold_12khz_db", "threshold_18khz_db", "threshold_24khz_db",
                )},
            },
        )
        recording.mice.set([animal])

    for animal in [a for a in animals if a.mouse_id.startswith("GC6")][:6]:
        for sequence in (1, 2):
            recording = Recording.objects.create(
                experiment=imaging_experiment, recording_type=imaging, owner=users["tom"],
                recording_date=animal.date_of_birth + timedelta(days=rng.randint(8, 12)),
                data_paths=[f"/data/imaging/{animal.mouse_id}/seq{sequence:02d}"],
                values={
                    "sequence_number": sequence, "objective": "16x", "pixel_width": 1024, "pixel_height": 256,
                    "pixel_size_um": 0.72, "fps": 30.5, "frames": rng.randint(5000, 18000), "n_channels": 1,
                    "discarded": False, "anaesthetic": "Isoflurane 1.5%",
                },
            )
            recording.mice.set([animal])


@transaction.atomic
def register_on_licences(users):
    """Maya manages every licence; everyone except the read-only user works
    under them, so pages such as Procedures show their editing actions."""
    staff = [user for username, user in users.items() if username != "ines"]
    for licence in ProjectLicence.objects.all():
        licence.manager = users["maya"]
        licence.save(update_fields=["manager"])
        licence.members.set(staff)


def main():
    reset()
    users = make_users()
    protocols = {
        "breeding": Protocol.objects.create(
            licence_reference="PP0000000", protocol_number=1,
            name="Breeding and maintenance of genetically altered mice", max_severity="Mild",
        ),
        "hearing": Protocol.objects.create(
            licence_reference="PP0000000", protocol_number=2,
            name="Assessment and restoration of auditory function", max_severity="Moderate",
        ),
    }
    register_on_licences(users)
    lines, crossings = make_genetics()
    animals = make_animals(users, lines, crossings, protocols)
    make_procedures(users, animals)
    make_projects(users, animals)
    print(f"Demo data ready: {len(animals)} animals, {Procedure.objects.count()} procedures, "
          f"{Recording.objects.count()} recordings. Sign in as 'maya' / '{DEMO_PASSWORD}'.")


if __name__ == "__main__":
    main()

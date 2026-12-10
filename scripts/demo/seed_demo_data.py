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
    Crossing, Experiment, Mouse, MouseGenotype, MouseLine, Procedure, ProcedureType,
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
    Crossing.objects.all().delete()
    MouseLine.objects.all().delete()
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
            ("C57BL/6J", True), ("CBA/CaJ", True), ("Sst-Cre", False),
            ("Pvalb-Cre", False), ("Ai14 (tdTomato)", False), ("Ai32 (ChR2)", False),
        ]
    }
    crossings = {
        "b6": resolve_crossing(mouse, [lines["C57BL/6J"]])[0],
        "sst": resolve_crossing(mouse, [lines["Sst-Cre"], lines["Ai14 (tdTomato)"]])[0],
        "pv": resolve_crossing(mouse, [lines["Pvalb-Cre"], lines["Ai32 (ChR2)"]])[0],
        "cba": resolve_crossing(mouse, [lines["CBA/CaJ"]])[0],
    }
    return lines, crossings


GENOTYPES = {
    "b6": [("C57BL/6J", ["wt"])],
    "sst": [("Sst-Cre", ["cre", "wt"]), ("Ai14 (tdTomato)", ["het", "hom"])],
    "pv": [("Pvalb-Cre", ["cre", "wt"]), ("Ai32 (ChR2)", ["hom", "het", "wt"])],
    "cba": [("CBA/CaJ", ["wt"])],
}


def make_animals(users, lines, crossings, protocols):
    breeders = [users["maya"], users["tom"], users["priya"]]
    animals = []
    plan = [
        ("B6J", "b6", protocols["hearing"], 14, date(2026, 9, 18)),
        ("SST", "sst", protocols["hearing"], 10, date(2026, 8, 7)),
        ("PVC", "pv", protocols["breeding"], 10, date(2026, 10, 30)),
        ("CBA", "cba", protocols["breeding"], 6, date(2025, 2, 21)),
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
            ("Noise exposure", "Octave-band noise under anaesthesia"),
            ("Cranial window", "Chronic window over auditory cortex"),
            ("Two-photon imaging", "In vivo imaging of auditory cortex"),
        ]
    }
    exposed = set()
    staff = [users["maya"], users["tom"], users["priya"], users["lukas"]]
    for animal in animals:
        Procedure.objects.create(
            mouse=animal, procedure_type=types["Ear biopsy"], performed_by=rng.choice(staff),
            date=animal.date_of_birth + timedelta(days=rng.randint(10, 14)),
        )
        if animal.mouse_id.startswith("B6J") and rng.random() < 0.6:
            exposed.add(animal.mouse_id)
            Procedure.objects.create(
                mouse=animal, procedure_type=types["Noise exposure"], performed_by=users["priya"],
                date=animal.date_of_birth + timedelta(days=rng.randint(28, 35)), notes="8-16 kHz, 100 dB SPL, 2 h.",
            )
        if animal.mouse_id[:3] in {"B6J", "CBA"} and rng.random() < 0.7:
            Procedure.objects.create(
                mouse=animal, procedure_type=types["ABR recording"], performed_by=rng.choice([users["priya"], users["lukas"]]),
                date=min(TODAY, animal.date_of_birth + timedelta(days=rng.randint(45, 70))),
            )
        if animal.mouse_id.startswith("SST") and rng.random() < 0.7:
            window = animal.date_of_birth + timedelta(days=rng.randint(56, 63))
            Procedure.objects.create(
                mouse=animal, procedure_type=types["Cranial window"], performed_by=users["tom"], date=window,
            )
            Procedure.objects.create(
                mouse=animal, procedure_type=types["Two-photon imaging"], performed_by=users["tom"],
                date=min(TODAY, window + timedelta(days=rng.randint(14, 28))),
            )
    return exposed


def make_projects(users, animals, exposed):
    abr = RecordingType.objects.get(slug="abr")
    imaging = RecordingType.objects.get(slug="imaging")

    def project(name, owner, members, description, start, active=True):
        item = Project.objects.create(
            name=name, description=description, start_date=start, active=active, created_by=owner,
        )
        item.members.set([owner, *members])
        return item

    noise = project("Noise-induced hearing loss", users["priya"], [users["lukas"], users["maya"]],
                    "Threshold shifts and recovery after a single noise exposure.", date(2026, 9, 1))
    imaging_project = project("Interneurons in auditory cortex", users["tom"], [users["priya"]],
                              "Two-photon imaging of Sst interneurons during sound presentation.", date(2026, 10, 1))
    project("Optogenetics of PV interneurons", users["lukas"], [users["maya"]],
            "Silencing parvalbumin interneurons during tone detection.", date(2026, 11, 10))
    project("Ageing cohort (CBA/CaJ)", users["maya"], [],
            "Longitudinal ABR in a strain without early hearing loss.", date(2025, 3, 1), active=False)

    abr_experiment = Experiment.objects.create(
        project=noise, name="ABR after noise exposure", recording_type=abr, created_by=users["priya"],
        start_date=date(2026, 10, 20), description="Click and tone thresholds 2-6 weeks after exposure.",
    )
    Experiment.objects.create(
        project=noise, name="Baseline ABR", recording_type=abr, created_by=users["lukas"],
        start_date=date(2026, 10, 15),
    )
    imaging_experiment = Experiment.objects.create(
        project=imaging_project, name="Sound-evoked activity", recording_type=imaging,
        created_by=users["tom"], start_date=date(2026, 10, 18),
    )

    for animal in [a for a in animals if a.mouse_id.startswith("B6J")][:10]:
        treated = animal.mouse_id in exposed
        base = 65 if treated else 30
        recording = Recording.objects.create(
            experiment=abr_experiment, recording_type=abr, owner=rng.choice([users["priya"], users["lukas"]]),
            recording_date=min(TODAY, animal.date_of_birth + timedelta(days=rng.randint(45, 70))),
            data_paths=[f"/data/abr/2026/{animal.mouse_id}"],
            notes="Noise exposed" if treated else "Unexposed control",
            values={
                "anaesthetic": "Ketamine/xylazine",
                "click_threshold_db": base + rng.randint(-5, 10),
                **{key: base + rng.randint(-5, 20) for key in (
                    "threshold_6khz_db", "threshold_12khz_db", "threshold_18khz_db", "threshold_24khz_db",
                )},
            },
        )
        recording.mice.set([animal])

    for animal in [a for a in animals if a.mouse_id.startswith("SST")][:6]:
        for sequence in (1, 2):
            recording = Recording.objects.create(
                experiment=imaging_experiment, recording_type=imaging, owner=users["tom"],
                recording_date=min(TODAY, animal.date_of_birth + timedelta(days=rng.randint(75, 100))),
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
            name="Protocol 1", max_severity="Mild",
        ),
        "hearing": Protocol.objects.create(
            licence_reference="PP0000000", protocol_number=2,
            name="Protocol 2", max_severity="Moderate",
        ),
    }
    register_on_licences(users)
    lines, crossings = make_genetics()
    animals = make_animals(users, lines, crossings, protocols)
    exposed = make_procedures(users, animals)
    make_projects(users, animals, exposed)
    print(f"Demo data ready: {len(animals)} animals, {Procedure.objects.count()} procedures, "
          f"{Recording.objects.count()} recordings. Sign in as 'maya' / '{DEMO_PASSWORD}'.")


if __name__ == "__main__":
    main()

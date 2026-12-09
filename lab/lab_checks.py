"""Lab book consistency checks shown on the Needs attention page.

Each check returns the active (not archived) animals that break one rule.
To add a check, write a function returning a Mouse queryset and list it in
``CHECKS``.
"""
from datetime import timedelta
from itertools import groupby

from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from .models import Mouse

WEANING_AGE_DAYS = 21
MAX_REGULATED_AGE_DAYS = 180


def temporary_id_after_weaning(today):
    return Mouse.objects.filter(
        status="Alive",
        id_status__in=[Mouse.ID_TEMPORARY, Mouse.ID_UNKNOWN],
        date_of_birth__lt=today - timedelta(days=WEANING_AGE_DAYS),
    )


def alive_after_regulated_age_limit(today):
    return Mouse.objects.filter(
        status="Alive",
        protocol__allows_regulated_procedures=True,
        date_of_birth__lt=today - timedelta(days=MAX_REGULATED_AGE_DAYS),
    )


def deceased_without_cull_date(today):
    return Mouse.objects.filter(status="Deceased", cull_date__isnull=True)


CHECKS = [
    {
        "key": "temporary-id",
        "title": f"Temporary or unknown ID after P{WEANING_AGE_DAYS}",
        "description": (
            f"Alive animals older than {WEANING_AGE_DAYS} days whose ID is still "
            "temporary or unknown. Assign their permanent IDs."
        ),
        "query": temporary_id_after_weaning,
    },
    {
        "key": "not-culled",
        "title": f"Not culled after {MAX_REGULATED_AGE_DAYS} days",
        "description": (
            f"Alive animals older than {MAX_REGULATED_AGE_DAYS} days on a protocol "
            "that allows regulated procedures, whether or not they had one. "
            "Mark them Deceased with a cull date, or check their protocol."
        ),
        "query": alive_after_regulated_age_limit,
    },
    {
        "key": "missing-cull-date",
        "title": "Deceased without a cull date",
        "description": "Animals marked Deceased that have no cull date. Add the cull date.",
        "query": deceased_without_cull_date,
    },
]


def count_problem_animals(today=None):
    """Number of animals with at least one problem, for the home page card."""
    today = today or timezone.localdate()
    condition = Q()
    for check in CHECKS:
        condition |= Q(pk__in=check["query"](today).values("pk"))
    return Mouse.objects.filter(condition).count()


def build_lab_checks(today=None):
    """Every check with its animals grouped by date of birth and crossing."""
    today = today or timezone.localdate()
    sections = []
    for check in CHECKS:
        mice = (
            check["query"](today)
            .select_related("protocol")
            .order_by("date_of_birth", "crossing", "mouse_id")
        )
        groups = []
        for (date_of_birth, crossing), members in groupby(
            mice, key=lambda mouse: (mouse.date_of_birth, mouse.crossing),
        ):
            members = list(members)
            ids = [mouse.mouse_id for mouse in members]
            protocols = sorted({str(mouse.protocol) for mouse in members})
            groups.append({
                "date_of_birth": date_of_birth,
                "crossing": crossing,
                "protocols": protocols,
                "mouse_ids": ids,
                "mice": [
                    {
                        "mouse_id": mouse.mouse_id,
                        "url": _animal_url(mouse),
                        # Only worth repeating per animal when the group mixes protocols.
                        "protocol": str(mouse.protocol) if len(protocols) > 1 else "",
                    }
                    for mouse in members
                ],
                "count": len(ids),
                "summary_url": _summary_url(ids),
            })
        sections.append({
            "key": check["key"],
            "title": check["title"],
            "description": check["description"],
            "groups": groups,
            "count": sum(group["count"] for group in groups),
        })
    return sections


def _animal_url(mouse):
    from .views.common import url_with_query_params

    return url_with_query_params(
        reverse("lab:animal_summary", args=[mouse.pk]),
        return_url=reverse("lab:lab_checks"),
    )


def _summary_url(mouse_ids):
    from .views.common import url_with_query_params

    return url_with_query_params(
        reverse("lab:view_selected_mice_all"),
        selected_mouse=mouse_ids,
        return_url=reverse("lab:lab_checks"),
    )

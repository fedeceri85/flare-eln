"""Share codes as phrases: the words after the m-/r- prefix.

The same words under m- and r- are one phrase. Read-only access to lab."""
from datetime import datetime, time

from django.db.models import Count, IntegerField, Min, OuterRef, Subquery, Value
from django.db.models.functions import Coalesce, Substr
from django.utils import timezone

from lab.models import SharedLink

from .models import Vote


def phrase_of(code):
    """``m-wobbly-pickle`` → ``wobbly-pickle``."""
    return code.split("-", 1)[1] if "-" in code else code


def display_phrase(phrase):
    return phrase.replace("-", " ")


def normalize_phrase(value):
    """Turn typed text ("Wobbly  pickle") into the stored form ("wobbly-pickle")."""
    return "-".join(str(value or "").lower().replace("-", " ").split())


def _bounds(start, end):
    tz = timezone.get_current_timezone()
    return (
        timezone.make_aware(datetime.combine(start, time.min), tz),
        timezone.make_aware(datetime.combine(end, time.min), tz),
    )


def codes_made_between(start, end):
    """Share codes created on days start … end - 1 (dates, server time zone)."""
    start_at, end_at = _bounds(start, end)
    return SharedLink.objects.filter(created_at__gte=start_at, created_at__lt=end_at)


def phrases(start, end):
    """One row per phrase with a code made in [start, end):
    ``phrase`` and ``first_seen`` (when its first code in that span was made)."""
    # Every code is a one-letter prefix, a hyphen, then the words.
    return (
        codes_made_between(start, end)
        .annotate(phrase=Substr("code", 3))
        .values("phrase")
        .annotate(first_seen=Min("created_at"))
        .order_by()
    )


def phrase_in(phrase, start, end):
    return bool(phrase) and codes_made_between(start, end).filter(
        code__in=[f"m-{phrase}", f"r-{phrase}"],
    ).exists()


def vote_count(**filters):
    votes = (
        Vote.objects.filter(phrase=OuterRef("phrase"), **filters)
        .order_by()
        .values("phrase")
        .annotate(total=Count("pk"))
        .values("total")[:1]
    )
    return Coalesce(Subquery(votes, output_field=IntegerField()), Value(0))


def creators(phrase_list, start, end):
    """phrase → the people who generated its codes in [start, end),
    earliest first; ``None`` stands for a deleted account."""
    wanted = [f"{prefix}-{phrase}" for phrase in phrase_list for prefix in ("m", "r")]
    found = {}
    links = (
        codes_made_between(start, end)
        .filter(code__in=wanted)
        .select_related("created_by")
        .order_by("created_at", "pk")
    )
    for link in links:
        people = found.setdefault(phrase_of(link.code), [])
        if link.created_by not in people:
            people.append(link.created_by)
    return found

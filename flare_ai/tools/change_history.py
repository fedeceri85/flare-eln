"""Read-only helpers that let the animal search filter on record history.

History events point to animals in three ways, the same ones the animal
summary's History tab uses:

- animal events store the animal's permanent identity in record_id;
- procedure events store the procedure's primary key in record_id;
- recording events list every involved animal identity in animal_identities.

Only animal, procedure and recording events are searched. Project, experiment
and user-access events are never exposed to the assistant.
"""

from django.contrib.auth import get_user_model
from django.db.models import CharField, Q
from django.db.models.functions import Cast
from django.utils import timezone

from lab.history import build_animal_history_tables, history_field_label
from lab.models import HistoryEvent, Mouse, Procedure, RecordingField, SharedAnimalIdentity
from lab.user_display import user_display_name, user_initials

ANIMAL_RECORD_TYPES = ("animal", "procedure", "recording")
HISTORY_FILTER_FIELDS = (
    "changed_by", "changed_by_id", "changed_from", "changed_to",
    "change_record", "change_action", "changed_field",
)
MAX_CHANGES_PER_ANIMAL = 5
MAX_FIELDS_PER_CHANGE = 8
MAX_VALUE_LENGTH = 200

# Recording event keys that are not model fields (custom values use "value:<key>").
RECORDING_KEYS = {
    "owner", "experiment", "recording_type", "recording_date", "animals",
    "data_paths", "notes", "images", "documents",
}


def uses_history_filters(filters):
    return any(getattr(filters, name) is not None for name in HISTORY_FILTER_FIELDS)


def person_summary(user):
    return {
        "user_id": user.pk,
        "name": user_display_name(user),
        "username": user.get_username(),
        "initials": user_initials(user),
    }


def matching_people(text):
    """Accounts whose login name, first name, last name or initials match.

    Every word must match one of the name fields, so "Federico Ceriani" matches
    first and last name together. Short single words are also compared with
    the initials shown in name tags (for example "FC").
    """
    User = get_user_model()
    words = text.split()
    people = User.objects.all()
    for word in words:
        people = people.filter(
            Q(username__icontains=word)
            | Q(first_name__icontains=word)
            | Q(last_name__icontains=word)
        )
    found = {user.pk: user for user in people}
    if len(words) == 1 and text.isalpha() and len(text) <= 4:
        for user in User.objects.exclude(pk__in=found):
            if user.first_name.strip() and user_initials(user).lower() == text.lower():
                found[user.pk] = user
    return sorted(found.values(), key=lambda user: (user_display_name(user).lower(), user.pk))


def resolve_changed_by(filters):
    """Return (people, problem). problem is a tool result to return instead."""
    User = get_user_model()
    if filters.changed_by_id is not None:
        user = User.objects.filter(pk=filters.changed_by_id).first()
        if user is None:
            return [], {"status": "unknown_person", "message": "No account has that user ID."}
        return [user], None
    if filters.changed_by is None:
        return [], None
    people = matching_people(filters.changed_by)
    if len(people) > 1:
        return people, {
            "status": "ambiguous_person",
            "message": (
                f"{len(people)} people match {filters.changed_by!r}. Ask the user which "
                "person they mean, then search again with changed_by_id."
            ),
            "people": [person_summary(user) for user in people[:10]],
        }
    return people, None


def matching_field_keys(text):
    """History change keys whose field name or label contains the text."""
    needle = text.lower().strip()
    keys = set()
    for record_type, model in (("animal", Mouse), ("procedure", Procedure)):
        for field in model._meta.concrete_fields:
            label = history_field_label(field.name, record_type).lower()
            if needle in field.name.lower().replace("_", " ") or needle in label or needle == field.name.lower():
                keys.add(field.name)
    for key in RECORDING_KEYS:
        if needle in key.replace("_", " ") or needle in history_field_label(key, "recording").lower():
            keys.add(key)
    for key, label, units in RecordingField.objects.values_list("key", "label", "units"):
        if needle in key.lower() or needle in label.lower() or (units and needle in units.lower()):
            keys.add(f"value:{key}")
    return sorted(keys)


def history_event_filter(filters, people):
    """A Q on HistoryEvent for the requested history conditions."""
    condition = Q(record_type__in=ANIMAL_RECORD_TYPES)
    if filters.changed_by_id is not None:
        condition &= Q(actor__in=people)
    elif filters.changed_by is not None:
        # Accounts deleted since the change keep their saved login name.
        condition &= Q(actor__in=people) | Q(
            actor__isnull=True, actor_name__icontains=filters.changed_by
        )
    if filters.changed_from is not None:
        condition &= Q(occurred_at__date__gte=filters.changed_from)
    if filters.changed_to is not None:
        condition &= Q(occurred_at__date__lte=filters.changed_to)
    if filters.change_record is not None:
        condition &= Q(record_type=filters.change_record)
    if filters.change_action is not None:
        condition &= Q(action=filters.change_action)
    if filters.changed_field is not None:
        keys = matching_field_keys(filters.changed_field)
        condition &= Q(changes__has_any_keys=keys) if keys else Q(pk__in=[])
    return condition


def animals_with_events(mice, event_filter):
    """Restrict a Mouse queryset to animals involved in matching events."""
    events = HistoryEvent.objects.filter(event_filter)
    animal_ids = events.filter(record_type="animal").values("record_id")
    procedure_ids = events.filter(record_type="procedure").values("record_id")
    procedure_mice = Procedure.all_objects.alias(
        ai_history_pk=Cast("pk", CharField())
    ).filter(ai_history_pk__in=procedure_ids).values("mouse_id")
    recording_mice = SharedAnimalIdentity.objects.filter(
        history_events__in=events.filter(record_type="recording"),
        mouse__isnull=False,
    ).values("mouse_id")
    return mice.alias(
        ai_history_identity=Cast("sharing_identity__id", CharField())
    ).filter(
        Q(ai_history_identity__in=animal_ids)
        | Q(pk__in=procedure_mice)
        | Q(pk__in=recording_mice)
    )


def _shorten(value):
    value = str(value)
    return value if len(value) <= MAX_VALUE_LENGTH else value[:MAX_VALUE_LENGTH - 1] + "…"


def matching_changes(mice, event_filter):
    """The most recent matching changes for each animal, keyed by mouse pk."""
    results = {}
    for table in build_animal_history_tables(mice, event_filter=event_filter):
        events = table["events"]
        results[table["mouse"].pk] = {
            "matching_change_count": len(events),
            "matching_changes": [
                {
                    "when": timezone.localtime(event["occurred_at"]).strftime("%Y-%m-%d %H:%M"),
                    "record": event["record"],
                    "action": event["action"],
                    "by": event["actor_display"],
                    "source": event["source"],
                    "changes": [
                        {
                            "field": change["label"],
                            "before": _shorten(change["before"]),
                            "after": _shorten(change["after"]),
                        }
                        for change in event["changes"][:MAX_FIELDS_PER_CHANGE]
                    ],
                    **({"reason": _shorten(event["reason"])} if event["reason"] else {}),
                }
                for event in events[:MAX_CHANGES_PER_ANIMAL]
            ],
        }
    return results

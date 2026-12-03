"""Explicit, transaction-bound history capture for scientific records."""

from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date, datetime, time
from decimal import Decimal
import json
from uuid import UUID, uuid4

from django.core.exceptions import FieldDoesNotExist
from django.db import transaction
from django.db.models import BooleanField, DateField
from django.db.models import Q
from django.utils.dateparse import parse_date
from django.utils.formats import date_format

from .models import HistoryEvent, Mouse, SharedAnimalIdentity


_active_animal_tracker = ContextVar("active_animal_history_tracker", default=None)


def _json_value(value):
    if isinstance(value, (date, datetime, time, Decimal, UUID)):
        return str(value)
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


def animal_snapshot(mouse):
    """Return a deterministic, JSON-safe snapshot of concrete Mouse fields."""
    return {
        field.name: _json_value(getattr(mouse, field.attname))
        for field in Mouse._meta.concrete_fields
    }


def snapshot_changes(before, after):
    if before is None or after is None:
        return {}
    return {
        field: {"from": before.get(field), "to": after.get(field)}
        for field in sorted(set(before) | set(after))
        if before.get(field) != after.get(field)
    }


def current_animal_tracker():
    return _active_animal_tracker.get()


HISTORY_FIELD_LABELS = {
    "mouse_id": "Animal ID",
    "tattoo": "Local identifier",
    "added_by": "Added by user ID",
    "mother": "Mother Animal ID",
    "father": "Father Animal ID",
    "protocol": "Protocol ID",
    "crossing_definition": "Crossing ID",
}
HISTORY_ACTION_LABELS = {
    "create": "Created",
    "update": "Updated",
    "delete": "Deleted",
}
HISTORY_SOURCE_LABELS = {
    "web": "Web interface",
    "spreadsheet-import": "Spreadsheet import",
    "family-maintenance": "Family maintenance",
    "management-command": "Management command",
    "system": "System",
}


def _history_field(field_name):
    try:
        return Mouse._meta.get_field(field_name)
    except FieldDoesNotExist:
        return None


def history_field_label(field_name):
    field = _history_field(field_name)
    return HISTORY_FIELD_LABELS.get(
        field_name,
        str(field.verbose_name).capitalize() if field else field_name.replace("_", " ").capitalize(),
    )


def history_value(field_name, value):
    if value is None or value == "":
        return "—"
    field = _history_field(field_name)
    if isinstance(field, BooleanField):
        return "Yes" if value else "No"
    if isinstance(field, DateField) and isinstance(value, str):
        parsed = parse_date(value)
        if parsed is not None:
            return date_format(parsed, "j M Y")
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def build_animal_history_tables(mice):
    """Build one complete, display-ready event table per selected animal."""
    mice = list(mice)
    identities = {
        identity.mouse_id: identity
        for identity in SharedAnimalIdentity.objects.filter(
            mouse_id__in=[mouse.pk for mouse in mice],
        )
    }
    record_ids = [str(identity.pk) for identity in identities.values()]
    events_by_record = {record_id: [] for record_id in record_ids}
    field_order = {
        field.name: position
        for position, field in enumerate(Mouse._meta.concrete_fields)
    }
    events = HistoryEvent.objects.select_related("actor").only(
        "record_id",
        "occurred_at",
        "action",
        "source",
        "actor",
        "actor_name",
        "changes",
    ).filter(record_type="animal", record_id__in=record_ids)
    for event in events:
        changes = event.changes if isinstance(event.changes, dict) else {}
        change_rows = [
            {
                "label": history_field_label(field_name),
                "before": history_value(field_name, values.get("from")),
                "after": history_value(field_name, values.get("to")),
            }
            for field_name, values in sorted(
                changes.items(),
                key=lambda item: (field_order.get(item[0], len(field_order)), item[0]),
            )
            if isinstance(values, dict)
        ]
        summary = {
            "create": "Record created",
            "delete": "Record deleted",
            "update": "Record updated",
        }.get(event.action, "Record changed")
        events_by_record.setdefault(event.record_id, []).append({
            "occurred_at": event.occurred_at,
            "action": HISTORY_ACTION_LABELS.get(event.action, event.action.replace("-", " ").title()),
            "actor": event.actor_name or (event.actor.get_username() if event.actor_id else "Unknown"),
            "source": HISTORY_SOURCE_LABELS.get(event.source, event.source.replace("-", " ").title()),
            "changes": change_rows,
            "summary": summary,
        })
    return [
        {
            "mouse": mouse,
            "events": events_by_record.get(str(identities[mouse.pk].pk), []) if mouse.pk in identities else [],
        }
        for mouse in mice
    ]


class AnimalChangeTracker:
    def __init__(self, *, actor=None, source, batch_id=None):
        if actor is not None and not getattr(actor, "is_authenticated", False):
            actor = None
        self.actor = actor
        self.actor_name = actor.get_username() if actor is not None else ""
        self.source = source
        self.batch_id = batch_id or uuid4()
        self._before = {}
        self._recorded = False

    def _identity(self, mouse):
        identity, _ = SharedAnimalIdentity.objects.get_or_create(mouse=mouse)
        return identity

    def watch(self, mice):
        if isinstance(mice, Mouse):
            mice = [mice]
        for mouse in mice:
            identity = self._identity(mouse)
            self._before.setdefault(identity.pk, animal_snapshot(mouse))
        return self

    def watch_ids(self, mouse_ids):
        mice = Mouse.objects.filter(pk__in=set(mouse_ids)).order_by("pk")
        return self.watch(mice)

    def watch_with_children(self, mice):
        if isinstance(mice, Mouse):
            mice = [mice]
        mice = list(mice)
        mouse_ids = [mouse.pk for mouse in mice]
        children = Mouse.objects.filter(
            Q(mother_id__in=mouse_ids) | Q(father_id__in=mouse_ids)
        ).order_by("pk")
        return self.watch([*mice, *children])

    def created(self, mice):
        if isinstance(mice, Mouse):
            mice = [mice]
        for mouse in mice:
            identity = self._identity(mouse)
            self._before.setdefault(identity.pk, None)
        return self

    def record(self):
        if self._recorded:
            return []
        self._recorded = True
        identities = {
            identity.pk: identity
            for identity in SharedAnimalIdentity.objects.select_related("mouse").filter(
                pk__in=self._before,
            )
        }
        events = []
        for identity_id, before in self._before.items():
            identity = identities[identity_id]
            after = animal_snapshot(identity.mouse) if identity.mouse_id else None
            if before == after:
                continue
            if before is None:
                action = "create"
            elif after is None:
                action = "delete"
            else:
                action = "update"
            events.append(HistoryEvent(
                record_type="animal",
                record_id=str(identity_id),
                record_label=(after or before or {}).get("mouse_id", ""),
                action=action,
                source=self.source,
                actor=self.actor,
                actor_name=self.actor_name,
                before=before,
                after=after,
                changes=snapshot_changes(before, after),
                batch_id=self.batch_id,
            ))
        if events:
            HistoryEvent.objects.bulk_create(events)
        return events


@contextmanager
def track_animal_changes(*, actor=None, source, mice=(), include_children=False):
    with transaction.atomic():
        tracker = AnimalChangeTracker(actor=actor, source=source)
        if include_children:
            tracker.watch_with_children(mice)
        else:
            tracker.watch(mice)
        token = _active_animal_tracker.set(tracker)
        try:
            yield tracker
            tracker.record()
        finally:
            _active_animal_tracker.reset(token)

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

from .models import HistoryEvent, Mouse, Procedure, SharedAnimalIdentity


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


def procedure_snapshot(procedure):
    """Return a deterministic, JSON-safe snapshot of concrete Procedure fields."""
    return {
        field.name: _json_value(getattr(procedure, field.attname))
        for field in Procedure._meta.concrete_fields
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
    "archived_at": "Deleted at",
}
PROCEDURE_HISTORY_FIELD_LABELS = {
    "procedure_id": "Procedure ID",
    "procedure_type": "Procedure type ID",
    "mouse": "Animal ID",
    "cancelled_at": "Cancelled at",
    "cancelled_by": "Cancelled by user ID",
    "cancellation_reason": "Cancellation reason",
}
HISTORY_ACTION_LABELS = {
    "create": "Created",
    "update": "Updated",
    "delete": "Deleted",
    "cancel": "Cancelled",
    "restore": "Restored",
}
HISTORY_SOURCE_LABELS = {
    "web": "Web interface",
    "spreadsheet-import": "Spreadsheet import",
    "family-maintenance": "Family maintenance",
    "management-command": "Management command",
    "system": "System",
}


def _history_model(record_type):
    return Procedure if record_type == "procedure" else Mouse


def _history_field(field_name, record_type="animal"):
    try:
        return _history_model(record_type)._meta.get_field(field_name)
    except FieldDoesNotExist:
        return None


def history_field_label(field_name, record_type="animal"):
    field = _history_field(field_name, record_type)
    labels = PROCEDURE_HISTORY_FIELD_LABELS if record_type == "procedure" else HISTORY_FIELD_LABELS
    return labels.get(
        field_name,
        str(field.verbose_name).capitalize() if field else field_name.replace("_", " ").capitalize(),
    )


def history_value(field_name, value, record_type="animal"):
    if value is None or value == "":
        return "—"
    field = _history_field(field_name, record_type)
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
    animal_record_ids = [str(identity.pk) for identity in identities.values()]
    procedures = list(Procedure.all_objects.filter(mouse_id__in=[mouse.pk for mouse in mice]))
    procedure_mice = {str(procedure.pk): procedure.mouse_id for procedure in procedures}
    events_by_mouse = {mouse.pk: [] for mouse in mice}
    field_orders = {
        record_type: {
            field.name: position
            for position, field in enumerate(model._meta.concrete_fields)
        }
        for record_type, model in (("animal", Mouse), ("procedure", Procedure))
    }
    events = HistoryEvent.objects.select_related("actor").only(
        "record_type",
        "record_id",
        "record_label",
        "occurred_at",
        "action",
        "source",
        "actor",
        "actor_name",
        "changes",
        "reason",
    ).filter(
        Q(record_type="animal", record_id__in=animal_record_ids)
        | Q(record_type="procedure", record_id__in=procedure_mice)
    )
    animal_mice = {
        str(identity.pk): identity.mouse_id
        for identity in identities.values()
    }
    for event in events:
        mouse_id = (
            animal_mice.get(event.record_id)
            if event.record_type == "animal"
            else procedure_mice.get(event.record_id)
        )
        if mouse_id not in events_by_mouse:
            continue
        changes = event.changes if isinstance(event.changes, dict) else {}
        if event.action == "cancel":
            changes = {
                field_name: values
                for field_name, values in changes.items()
                if field_name not in {"cancelled_at", "cancelled_by", "cancellation_reason"}
            }
        field_order = field_orders[event.record_type]
        change_rows = [
            {
                "label": history_field_label(field_name, event.record_type),
                "before": history_value(field_name, values.get("from"), event.record_type),
                "after": history_value(field_name, values.get("to"), event.record_type),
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
            "cancel": "Procedure cancelled",
            "restore": "Record restored",
        }.get(event.action, "Record changed")
        events_by_mouse[mouse_id].append({
            "occurred_at": event.occurred_at,
            "record": "Animal" if event.record_type == "animal" else f"Procedure — {event.record_label}",
            "action": HISTORY_ACTION_LABELS.get(event.action, event.action.replace("-", " ").title()),
            "actor": event.actor_name or (event.actor.get_username() if event.actor_id else "Unknown"),
            "source": HISTORY_SOURCE_LABELS.get(event.source, event.source.replace("-", " ").title()),
            "changes": change_rows,
            "summary": summary,
            "reason": event.reason,
        })
    return [
        {
            "mouse": mouse,
            "events": sorted(
                events_by_mouse.get(mouse.pk, []),
                key=lambda event: event["occurred_at"],
                reverse=True,
            ),
        }
        for mouse in mice
    ]


class ProcedureChangeTracker:
    def __init__(self, *, actor=None, source, batch_id=None):
        if actor is not None and not getattr(actor, "is_authenticated", False):
            actor = None
        self.actor = actor
        self.actor_name = actor.get_username() if actor is not None else ""
        self.source = source
        self.batch_id = batch_id or uuid4()
        self._before = {}
        self._labels = {}
        self._reasons = {}
        self._recorded = False

    def watch(self, procedures):
        if isinstance(procedures, Procedure):
            procedures = [procedures]
        for procedure in procedures:
            self._before.setdefault(procedure.pk, procedure_snapshot(procedure))
            self._labels.setdefault(procedure.pk, str(procedure.procedure_type))
        return self

    def created(self, procedures):
        if isinstance(procedures, Procedure):
            procedures = [procedures]
        for procedure in procedures:
            self._before.setdefault(procedure.pk, None)
            self._labels.setdefault(procedure.pk, str(procedure.procedure_type))
        return self

    def cancelled(self, procedures, reason):
        if isinstance(procedures, Procedure):
            procedures = [procedures]
        self.watch(procedures)
        for procedure in procedures:
            self._reasons[procedure.pk] = reason
        return self

    def record(self):
        if self._recorded:
            return []
        self._recorded = True
        current = {
            procedure.pk: procedure
            for procedure in Procedure.all_objects.filter(pk__in=self._before)
        }
        events = []
        for procedure_id, before in self._before.items():
            procedure = current.get(procedure_id)
            after = procedure_snapshot(procedure) if procedure is not None else None
            if before == after:
                continue
            if before is None:
                action = "create"
            elif after is None:
                action = "delete"
            elif not before.get("cancelled_at") and after.get("cancelled_at"):
                action = "cancel"
            else:
                action = "update"
            events.append(HistoryEvent(
                record_type="procedure",
                record_id=str(procedure_id),
                record_label=self._labels.get(procedure_id, ""),
                action=action,
                source=self.source,
                actor=self.actor,
                actor_name=self.actor_name,
                before=before,
                after=after,
                changes=snapshot_changes(before, after),
                reason=self._reasons.get(procedure_id, ""),
                batch_id=self.batch_id,
            ))
        if events:
            HistoryEvent.objects.bulk_create(events)
        return events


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
            elif not before.get("archived_at") and after.get("archived_at"):
                action = "delete"
            elif before.get("archived_at") and not after.get("archived_at"):
                action = "restore"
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
def track_procedure_changes(*, actor=None, source, procedures=()):
    with transaction.atomic():
        tracker = ProcedureChangeTracker(actor=actor, source=source)
        tracker.watch(procedures)
        yield tracker
        tracker.record()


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

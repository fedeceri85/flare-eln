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

from .models import (
    Experiment,
    HistoryEvent,
    Mouse,
    Procedure,
    Project,
    Recording,
    SharedAnimalIdentity,
)
from .user_display import recording_user_value_plain, user_display_name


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


def project_experiment_snapshot(record):
    """Return a deterministic snapshot of project and experiment metadata."""
    snapshot = {
        field.name: _json_value(getattr(record, field.attname))
        for field in record._meta.concrete_fields
    }
    if record.pk:
        snapshot["members"] = sorted(record.members.values_list("pk", flat=True))
    return snapshot


def recording_snapshot(recording):
    """Return a readable, JSON-safe snapshot of a recording and its media."""
    snapshot = {
        "owner": recording.owner_id,
        "experiment": str(recording.experiment),
        "recording_type": str(recording.recording_type),
        "recording_date": _json_value(recording.recording_date),
        "animals": sorted(
            mouse.mouse_id
            for mouse in recording.mice(manager="all_objects").all()
        ),
        "data_paths": _json_value(recording.data_paths),
        "notes": recording.notes,
    }
    fields = {
        field.key: field
        for field in recording.recording_type.fields.all()
    }
    for key, value in sorted(recording.values.items()):
        field = fields.get(key)
        if field is not None and field.data_type in field.USER_TYPES:
            value = recording_user_value_plain(
                value, include_username=True,
                full_name=field.data_type == field.USER_FULLNAME_OR_TEXT,
            )
        snapshot[f"value:{key}"] = _json_value(value)
    snapshot["images"] = [
        {
            "id": str(image.pk),
            "name": image.original_name,
            "size_bytes": image.size_bytes,
            "width": image.width,
            "height": image.height,
        }
        for image in recording.images.all().order_by("created_at", "pk")
    ]
    snapshot["documents"] = [
        {
            "id": str(document.pk),
            "name": document.original_name,
            "size_bytes": document.size_bytes,
        }
        for document in recording.documents.all().order_by("created_at", "pk")
    ]
    labels = {
        f"value:{key}": (
            f"{field.label} ({field.units})" if field.units else field.label
        )
        for key, field in fields.items()
    }
    return snapshot, labels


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
RECORDING_HISTORY_FIELD_LABELS = {
    "owner": "Owner user ID",
    "experiment": "Experiment",
    "recording_type": "Recording type",
    "recording_date": "Recording date",
    "animals": "Animals",
    "data_paths": "Data paths",
    "notes": "Notes",
    "images": "Images",
    "documents": "PDF documents",
}
HISTORY_ACTION_LABELS = {
    "create": "Created",
    "update": "Updated",
    "delete": "Deleted",
    "cancel": "Cancelled",
    "restore": "Restored",
    "archive": "Archived",
    "deactivate": "Deactivated",
    "reactivate": "Reactivated",
}
HISTORY_SOURCE_LABELS = {
    "web": "Web interface",
    "spreadsheet-import": "Spreadsheet import",
    "family-maintenance": "Family maintenance",
    "management-command": "Management command",
    "system": "System",
}


def _history_model(record_type):
    if record_type == "procedure":
        return Procedure
    if record_type == "recording":
        return Recording
    return Mouse


def _history_field(field_name, record_type="animal"):
    try:
        return _history_model(record_type)._meta.get_field(field_name)
    except FieldDoesNotExist:
        return None


def history_field_label(field_name, record_type="animal"):
    field = _history_field(field_name, record_type)
    labels = (
        PROCEDURE_HISTORY_FIELD_LABELS
        if record_type == "procedure"
        else RECORDING_HISTORY_FIELD_LABELS
        if record_type == "recording"
        else HISTORY_FIELD_LABELS
    )
    if field_name in labels:
        return labels[field_name]
    # Reverse relations (recording images and documents) have no verbose_name.
    verbose_name = getattr(field, "verbose_name", None)
    return str(verbose_name).capitalize() if verbose_name else field_name.replace("_", " ").capitalize()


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
    if record_type == "recording" and field_name in {"animals", "data_paths"} and isinstance(value, list):
        return ", ".join(str(item) for item in value) or "—"
    if record_type == "recording" and field_name in {"images", "documents"} and isinstance(value, list):
        items = []
        for item in value:
            if not isinstance(item, dict):
                items.append(str(item))
                continue
            details = [f"{item.get('size_bytes', 0)} bytes"]
            if item.get("width") and item.get("height"):
                details.append(f"{item['width']}×{item['height']}")
            items.append(f"{item.get('name', 'Attachment')} ({'; '.join(details)})")
        return ", ".join(items) or "—"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def build_animal_history_tables(mice, event_filter=None):
    """Build one complete, display-ready event table per selected animal.

    event_filter, a Q on HistoryEvent, keeps only matching events (the AI's
    animal search uses it to show why an animal matched)."""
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
        for record_type, model in (("animal", Mouse), ("procedure", Procedure), ("recording", Recording))
    }
    events = HistoryEvent.objects.select_related("actor").prefetch_related("animal_identities").only(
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
        | Q(record_type="recording", animal_identities__in=identities.values())
    ).distinct()
    if event_filter is not None:
        events = events.filter(event_filter)
    animal_mice = {
        str(identity.pk): identity.mouse_id
        for identity in identities.values()
    }
    identities_by_pk = {
        identity.pk: identity.mouse_id
        for identity in identities.values()
    }
    for event in events:
        if event.record_type == "recording":
            mouse_ids = [
                identities_by_pk[identity.pk]
                for identity in event.animal_identities.all()
                if identity.pk in identities_by_pk
            ]
        else:
            mouse_id = (
                animal_mice.get(event.record_id)
                if event.record_type == "animal"
                else procedure_mice.get(event.record_id)
            )
            mouse_ids = [mouse_id] if mouse_id in events_by_mouse else []
        if not mouse_ids:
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
                "label": values.get("label") or history_field_label(field_name, event.record_type),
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
        display_event = {
            "occurred_at": event.occurred_at,
            "record": (
                "Animal"
                if event.record_type == "animal"
                else f"Procedure — {event.record_label}"
                if event.record_type == "procedure"
                else f"Recording — {event.record_label}"
            ),
            "action": HISTORY_ACTION_LABELS.get(event.action, event.action.replace("-", " ").title()),
            "actor": event.actor_name or (event.actor.get_username() if event.actor_id else "Unknown"),
            "actor_display": user_display_name(event.actor) if event.actor_id else (event.actor_name or "Unknown"),
            "source": HISTORY_SOURCE_LABELS.get(event.source, event.source.replace("-", " ").title()),
            "changes": change_rows,
            "summary": summary,
            "reason": event.reason,
        }
        for mouse_id in mouse_ids:
            events_by_mouse[mouse_id].append(display_event)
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


def _recording_event_rows(events):
    field_order = {
        field.name: position
        for position, field in enumerate(Recording._meta.concrete_fields)
    }
    field_order.update({"animals": 4, "data_paths": 5, "notes": 6, "images": 8, "documents": 9})
    rows = []
    for event in events:
        changes = event.changes if isinstance(event.changes, dict) else {}
        rows.append({
            "occurred_at": event.occurred_at,
            "record": f"Recording — {event.record_label}",
            "action": HISTORY_ACTION_LABELS.get(event.action, event.action.replace("-", " ").title()),
            "actor": event.actor_name or (event.actor.get_username() if event.actor_id else "Unknown"),
            "source": HISTORY_SOURCE_LABELS.get(event.source, event.source.replace("-", " ").title()),
            "changes": [
                {
                    "label": values.get("label") or history_field_label(field_name, "recording"),
                    "before": history_value(field_name, values.get("from"), "recording"),
                    "after": history_value(field_name, values.get("to"), "recording"),
                }
                for field_name, values in sorted(
                    changes.items(),
                    key=lambda item: (field_order.get(item[0], len(field_order)), item[0]),
                )
                if isinstance(values, dict)
            ],
            "summary": {
                "create": "Recording created",
                "update": "Recording updated",
                "delete": "Recording deleted",
            }.get(event.action, "Recording changed"),
            "reason": event.reason,
        })
    return rows


def build_recording_history(recording):
    events = HistoryEvent.objects.select_related("actor").filter(
        record_type="recording",
        record_id=str(recording.pk),
    )
    return _recording_event_rows(events)


def _recording_label(recording):
    return (
        f"{recording.recording_type} — {recording.recording_date} — "
        f"{recording.experiment.name}"
    )[:255]


def _recording_identity_ids(recording):
    identity_ids = set()
    for mouse in recording.mice(manager="all_objects").all():
        identity, _ = SharedAnimalIdentity.objects.get_or_create(mouse=mouse)
        identity_ids.add(identity.pk)
    return identity_ids


def _recording_changes(before, after, labels):
    before_values = before or {}
    after_values = after or {}
    changes = {}
    for field in sorted(set(before_values) | set(after_values)):
        old = before_values.get(field)
        new = after_values.get(field)
        if old == new:
            continue
        if before is None and new in (None, "", [], {}):
            continue
        if after is None and old in (None, "", [], {}):
            continue
        change = {"from": old, "to": new}
        if labels.get(field):
            change["label"] = labels[field]
        changes[field] = change
    return changes


class RecordingChangeTracker:
    def __init__(self, *, actor=None, source, batch_id=None):
        if actor is not None and not getattr(actor, "is_authenticated", False):
            actor = None
        self.actor = actor
        self.actor_name = actor.get_username() if actor is not None else ""
        self.source = source
        self.batch_id = batch_id or uuid4()
        self._before = {}
        self._labels = {}
        self._field_labels = {}
        self._animal_identities = {}
        self._recorded = False

    def watch(self, recordings):
        if isinstance(recordings, Recording):
            recordings = [recordings]
        for recording in recordings:
            snapshot, labels = recording_snapshot(recording)
            self._before.setdefault(recording.pk, snapshot)
            self._labels.setdefault(recording.pk, _recording_label(recording))
            self._field_labels.setdefault(recording.pk, labels)
            self._animal_identities.setdefault(
                recording.pk,
                _recording_identity_ids(recording),
            )
        return self

    def created(self, recordings):
        if isinstance(recordings, Recording):
            recordings = [recordings]
        for recording in recordings:
            self._before.setdefault(recording.pk, None)
            self._labels.setdefault(recording.pk, _recording_label(recording))
            self._field_labels.setdefault(recording.pk, {})
            self._animal_identities.setdefault(recording.pk, set())
        return self

    def record(self):
        if self._recorded:
            return []
        self._recorded = True
        current = {
            recording.pk: recording
            for recording in Recording.objects.select_related(
                "owner", "experiment", "recording_type",
            ).filter(pk__in=self._before)
        }
        events = []
        event_identities = []
        for recording_id, before in self._before.items():
            recording = current.get(recording_id)
            if recording is None:
                after, current_labels, current_identities = None, {}, set()
            else:
                after, current_labels = recording_snapshot(recording)
                current_identities = _recording_identity_ids(recording)
                self._labels[recording_id] = _recording_label(recording)
            labels = {**self._field_labels.get(recording_id, {}), **current_labels}
            if before == after:
                continue
            action = "create" if before is None else "delete" if after is None else "update"
            event = HistoryEvent(
                record_type="recording",
                record_id=str(recording_id),
                record_label=self._labels.get(recording_id, f"Recording {recording_id}"),
                action=action,
                source=self.source,
                actor=self.actor,
                actor_name=self.actor_name,
                before=before,
                after=after,
                changes=_recording_changes(before, after, labels),
                batch_id=self.batch_id,
            )
            events.append(event)
            event_identities.append(
                self._animal_identities.get(recording_id, set()) | current_identities
            )
        if not events:
            return []
        HistoryEvent.objects.bulk_create(events)
        through = HistoryEvent.animal_identities.through
        through.objects.bulk_create([
            through(
                historyevent_id=event.pk,
                sharedanimalidentity_id=identity_id,
            )
            for event, identity_ids in zip(events, event_identities)
            for identity_id in identity_ids
        ])
        return events


class ProjectExperimentChangeTracker:
    """Capture infrequent container metadata changes without adding user UI."""

    MODELS = {
        "project": Project,
        "experiment": Experiment,
    }

    def __init__(self, *, actor=None, source, batch_id=None):
        if actor is not None and not getattr(actor, "is_authenticated", False):
            actor = None
        self.actor = actor
        self.actor_name = actor.get_username() if actor is not None else ""
        self.source = source
        self.batch_id = batch_id or uuid4()
        self._before = {}
        self._labels = {}
        self._recorded = False

    @staticmethod
    def _record_type(record):
        if isinstance(record, Project):
            return "project"
        if isinstance(record, Experiment):
            return "experiment"
        raise TypeError("Only projects and experiments can be tracked.")

    @staticmethod
    def _label(record):
        if isinstance(record, Experiment):
            return f"{record.project.name} — {record.name}"[:255]
        return record.name[:255]

    def watch(self, records):
        if isinstance(records, (Project, Experiment)):
            records = [records]
        for record in records:
            record_type = self._record_type(record)
            stored = self.MODELS[record_type].objects.get(pk=record.pk)
            key = (record_type, record.pk)
            self._before.setdefault(key, project_experiment_snapshot(stored))
            self._labels.setdefault(key, self._label(stored))
        return self

    def created(self, records):
        if isinstance(records, (Project, Experiment)):
            records = [records]
        for record in records:
            key = (self._record_type(record), record.pk)
            self._before.setdefault(key, None)
            self._labels.setdefault(key, self._label(record))
        return self

    @staticmethod
    def _action(record_type, before, after):
        if before is None:
            return "create"
        if after is None:
            return "delete"
        if record_type == "project" and before.get("active") != after.get("active"):
            return "reactivate" if after.get("active") else "deactivate"
        if record_type == "experiment" and before.get("archived") != after.get("archived"):
            return "archive" if after.get("archived") else "restore"
        return "update"

    def record(self):
        if self._recorded:
            return []
        self._recorded = True
        events = []
        for (record_type, record_id), before in self._before.items():
            model = self.MODELS[record_type]
            record = model.objects.filter(pk=record_id).first()
            after = project_experiment_snapshot(record) if record is not None else None
            if before == after:
                continue
            if record is not None:
                self._labels[(record_type, record_id)] = self._label(record)
            events.append(HistoryEvent(
                record_type=record_type,
                record_id=str(record_id),
                record_label=self._labels.get((record_type, record_id), ""),
                action=self._action(record_type, before, after),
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
def track_recording_changes(*, actor=None, source, recordings=()):
    with transaction.atomic():
        tracker = RecordingChangeTracker(actor=actor, source=source)
        tracker.watch(recordings)
        yield tracker
        tracker.record()


@contextmanager
def track_project_experiment_changes(*, actor=None, source, records=()):
    with transaction.atomic():
        tracker = ProjectExperimentChangeTracker(actor=actor, source=source)
        tracker.watch(records)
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

"""Explicit, transaction-bound history capture for scientific records."""

from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date, datetime, time
from decimal import Decimal
from uuid import UUID, uuid4

from django.db import transaction
from django.db.models import Q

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

"""Tasks on the Needs attention page.

Someone who can assign tasks (lab/access.py) gives a task to one or more
Researchers or above: from a problem group (the task keeps the check and its
animals) or as free text. Problems themselves are not assigned; only tasks
count in the header badge.

A problem task closes by itself once none of its animals breaks the check. That
is checked whenever tasks are shown or counted, but only for the tasks' own
animals, looked up by primary key, so the cost does not grow with the size of
the animals table. Free-text tasks stay open until dismissed.
"""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Prefetch
from django.utils import timezone

from .access import eligible_collaborators
from .lab_checks import CHECKS_BY_KEY, _summary_url
from .models import Mouse, Task

RECENTLY_CLOSED_DAYS = 14


def task_assignees():
    """People a task can be given to: active Researchers and above."""
    return eligible_collaborators()


def _open(user=None):
    tasks = Task.objects.filter(closed_at__isnull=True)
    if user is not None:
        tasks = tasks.filter(people=user)
    return tasks


def refresh_tasks(tasks, today=None):
    """Close the problem tasks among the open ``tasks`` whose animals no longer
    break their check; return the others as a list. Each returned task has
    ``remaining``: its animals that still break the check, by ID."""
    today = today or timezone.localdate()
    tasks = list(
        tasks.select_related("assigned_by__appearance").prefetch_related(
            Prefetch("mice", queryset=Mouse.objects.order_by("mouse_id")),
            Prefetch("people", queryset=get_user_model().objects.select_related("appearance")),
        )
    )
    failing = {}
    for key in {task.check_key for task in tasks if task.check_key in CHECKS_BY_KEY}:
        pks = {mouse.pk for task in tasks if task.check_key == key for mouse in task.mice.all()}
        failing[key] = set(
            CHECKS_BY_KEY[key]["query"](today).filter(pk__in=pks).values_list("pk", flat=True)
        )
    still_open, fixed = [], []
    for task in tasks:
        mice = list(task.mice.all())
        if task.check_key in failing:
            task.remaining = [mouse for mouse in mice if mouse.pk in failing[task.check_key]]
            if not task.remaining:
                fixed.append(task.pk)
                continue
        else:
            # Free text, or a check that no longer exists: only dismissing closes it.
            task.remaining = mice
        still_open.append(task)
    if fixed:
        Task.objects.filter(pk__in=fixed, closed_at__isnull=True).update(
            closed_at=timezone.now(), close_reason=Task.FIXED, closed_by=None,
        )
    return still_open


def open_tasks(user=None):
    """Open tasks, refreshed; only ``user``'s when given."""
    return refresh_tasks(_open(user))


def open_task_count(user):
    """The header badge: the user's open tasks."""
    if not (user and user.is_authenticated):
        return 0
    mine = _open(user)
    if not mine.exclude(check_key="").exists():
        return mine.count()  # free text only: nothing to refresh
    return len(refresh_tasks(mine))


def recently_closed_tasks(user=None, days=RECENTLY_CLOSED_DAYS):
    tasks = Task.objects.filter(closed_at__gte=timezone.now() - timedelta(days=days))
    if user is not None:
        tasks = tasks.filter(people=user)
    return tasks.select_related("closed_by__appearance").prefetch_related(
        Prefetch("people", queryset=get_user_model().objects.select_related("appearance")),
    ).order_by("-closed_at")


def task_row(task, user):
    """What the Needs attention page shows for one open task."""
    check = CHECKS_BY_KEY.get(task.check_key)
    remaining_ids = [mouse.mouse_id for mouse in task.remaining]
    return {
        "task": task,
        "check_title": check["title"] if check else "",
        "is_problem": bool(check),
        "is_mine": any(person.pk == user.pk for person in task.people.all()),
        "remaining_ids": remaining_ids,
        "remaining_count": len(remaining_ids),
        "total_count": len(task.mice.all()),
        "summary_url": _summary_url(remaining_ids) if remaining_ids else "",
    }

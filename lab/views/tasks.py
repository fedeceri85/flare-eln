from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from ..access import can_assign_tasks
from ..forms.tasks import TaskForm
from ..lab_checks import CHECKS_BY_KEY
from ..models import Mouse, Task
from ..user_display import user_display_name


def _tasks_url():
    return reverse("lab:lab_checks") + "#tasks"


def create_task(request):
    """Assign a task: from a problem group (``check`` and ``mouse`` in the
    query) or, without them, as free text."""
    if not can_assign_tasks(request.user):
        raise PermissionDenied
    params = request.POST if request.method == "POST" else request.GET
    check = CHECKS_BY_KEY.get(params.get("check", ""))
    mice = []
    if check:
        mice = list(Mouse.objects.filter(pk__in=params.getlist("mouse")).order_by("mouse_id"))
        if not mice:
            check = None
    form = TaskForm(request.POST or None, initial={"title": check["title"] if check else ""})
    if request.method == "POST" and form.is_valid():
        task = form.save(commit=False)
        task.assigned_by = request.user
        task.check_key = check["key"] if check else ""
        task.save()
        form.save_m2m()
        task.mice.set(mice)
        names = ", ".join(user_display_name(person) for person in task.people.all())
        messages.success(request, f"Task assigned to {names}.")
        return redirect(_tasks_url())
    return render(request, "lab/task_form.html", {
        "form": form,
        "check": check,
        "mice": mice,
        "back_url": _tasks_url(),
    })


@require_POST
def dismiss_task(request, task_pk):
    if not can_assign_tasks(request.user):
        raise PermissionDenied
    task = get_object_or_404(Task, pk=task_pk)
    if task.is_open:
        task.closed_at = timezone.now()
        task.closed_by = request.user
        task.close_reason = Task.DISMISSED
        task.save(update_fields=["closed_at", "closed_by", "close_reason"])
        messages.success(request, f"Task dismissed: {task.title}")
    return redirect(_tasks_url())

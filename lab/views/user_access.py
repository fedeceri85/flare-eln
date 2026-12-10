from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from ..access import (
    can_edit_user_access,
    can_manage_lines_crossings,
    can_manage_project_members,
    can_manage_users,
    can_assign_tasks,
    can_use_ai,
    can_use_services,
)
from ..forms.user_access import ProjectMembersForm, UserAccessForm, user_role
from ..history import project_experiment_snapshot, snapshot_changes
from ..models import HistoryEvent, Project
from ..user_display import user_colour, user_display_name


def access_snapshot(user):
    capabilities = []
    if can_manage_lines_crossings(user):
        capabilities.append("manage_lines_crossings")
    if can_use_ai(user):
        capabilities.append("use_assistant")
    if can_use_services(user):
        capabilities.append("use_services")
    if can_assign_tasks(user):
        capabilities.append("assign_tasks")
    return {
        "username": user.get_username(),
        "display_name": user_display_name(user),
        "colour": user_colour(user),
        "is_active": user.is_active,
        "role": user_role(user),
        "capabilities": capabilities,
        "project_licences": sorted(
            user.project_licences.values_list("reference", flat=True)
        ) if user.pk else [],
    }


def record_access_event(actor, user, before, action="update"):
    after = access_snapshot(user)
    HistoryEvent.objects.create(
        record_type="user-access",
        record_id=str(user.pk),
        record_label=user.get_username(),
        action=action,
        source="web",
        actor=actor,
        actor_name=actor.get_username(),
        before=before,
        after=after,
        changes=snapshot_changes(before, after),
    )


def users_page(request):
    if not can_manage_users(request.user):
        raise PermissionDenied
    users = (
        get_user_model().objects
        .select_related("appearance")
        .prefetch_related("project_licences")
        .order_by("username")
    )
    rows = [
        {
            "user": user,
            "can_edit": can_edit_user_access(request.user, user),
            "display_name": user_display_name(user),
            "role": "Technical superuser" if user.is_superuser else user_role(user).replace("_", " ").title(),
            "capabilities": [
                label
                for allowed, label in (
                    (can_use_ai(user), "AI Assistant"),
                    (can_manage_lines_crossings(user), "Lines & Crossings"),
                    (can_use_services(user), "Services"),
                    (can_assign_tasks(user), "Tasks"),
                )
                if allowed
            ],
            "licences": sorted(licence.reference for licence in user.project_licences.all()),
        }
        for user in users
    ]
    rows.sort(key=lambda row: (row["display_name"].casefold(), row["user"].get_username().casefold()))
    return render(request, "lab/users_page.html", {"rows": rows})


def edit_user_access(request, user_pk=None):
    if not can_manage_users(request.user):
        raise PermissionDenied
    user = get_object_or_404(get_user_model(), pk=user_pk) if user_pk else get_user_model()()
    if user.is_superuser:
        raise PermissionDenied("Superusers can only be managed through Django administration.")
    if user.pk and not can_edit_user_access(request.user, user):
        raise PermissionDenied("Lab Managers can only edit Researcher and Read-only accounts.")
    before = access_snapshot(user) if user.pk else None
    form = UserAccessForm(
        request.POST or None, instance=user, actor=request.user,
    )
    if request.method == "POST" and form.is_valid():
        password_changed = bool(form.cleaned_data.get("password"))
        with transaction.atomic():
            user = form.save()
            record_access_event(request.user, user, before, "create" if before is None else "update")
            if password_changed and before is not None:
                HistoryEvent.objects.create(
                    record_type="user-access",
                    record_id=str(user.pk),
                    record_label=user.get_username(),
                    action="password-reset",
                    source="web",
                    actor=request.user,
                    actor_name=request.user.get_username(),
                    before=None,
                    after={"password_reset": True},
                    changes={"password": {"from": "unchanged", "to": "reset"}},
                )
        messages.success(request, f"Access for {user.get_username()} was saved.")
        return redirect("lab:users_page")
    return render(request, "lab/edit_user_access.html", {
        "form": form,
        "managed_user": user if user.pk else None,
        "is_new_user": not bool(user.pk),
    })


def edit_project_members(request, project_pk):
    project = get_object_or_404(Project, pk=project_pk)
    if not can_manage_project_members(request.user, project):
        raise PermissionDenied
    before = project_experiment_snapshot(project)
    form = ProjectMembersForm(request.POST or None, project=project, actor=request.user)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            form.save()
            after = project_experiment_snapshot(project)
            if before != after:
                HistoryEvent.objects.create(
                    record_type="project",
                    record_id=str(project.pk),
                    record_label=project.name,
                    action="update",
                    source="web",
                    actor=request.user,
                    actor_name=request.user.get_username(),
                    before=before,
                    after=after,
                    changes=snapshot_changes(before, after),
                )
        messages.success(request, f"Members for {project.name} were updated.")
        return redirect("lab:experiments_page", project.pk)
    return render(request, "lab/edit_project_members.html", {"form": form, "project": project})

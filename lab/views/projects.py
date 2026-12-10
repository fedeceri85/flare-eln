'Projects views and helpers.'

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, F, IntegerField, OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.clickjacking import xframe_options_sameorigin

from ..forms import ExperimentForm, ProjectForm
from ..access import (
    can_create_project,
    can_manage_experiment_members,
    can_manage_project_members,
    can_modify_experiment,
    can_modify_project,
)
from ..history import track_project_experiment_changes
from ..models import Experiment, Project, Recording, RecordingType
from ..ui import (
    EXPERIMENT_FILTER_SPECS,
    PROJECT_FILTER_SPECS,
    apply_filter_specs,
    build_experiments_table,
    build_filter_form,
    build_pagination,
    build_projects_table,
    build_record_count,
    build_service_experiment_cards,
    has_active_filters,
    experiment_page_sortable_fields,
    project_page_sortable_fields,
    read_filter_values,
)
from .common import (
    ensure_services_project,
    experiments_page_url,
    popup_aware_redirect,
    projects_page_url,
    safe_return_url,
    url_with_query_params,
)


def count_subquery(queryset, group_field):
    """Count related rows per outer row without joining into the page query,
    so member filters and distinct() cannot inflate the numbers."""
    return Coalesce(
        Subquery(
            queryset.order_by()
            .values(group_field)
            .annotate(total=Count("pk"))
            .values("total")[:1],
            output_field=IntegerField(),
        ),
        Value(0),
    )


def order_projects_page_queryset(queryset, sort, direction):
    if sort in {"start_date", "end_date"}:
        expression = (
            F(sort).desc(nulls_last=True)
            if direction == "desc"
            else F(sort).asc(nulls_last=True)
        )
        return queryset.order_by(expression, "name", "project_id")

    order_by_field = sort if direction == "asc" else f"-{sort}"
    return queryset.order_by(order_by_field, "project_id")


def order_experiments_page_queryset(queryset, sort, direction):
    if sort in {"start_date", "end_date"}:
        expression = (
            F(sort).desc(nulls_last=True)
            if direction == "desc"
            else F(sort).asc(nulls_last=True)
        )
        return queryset.order_by(expression, "name", "experiment_id")

    if sort == "recording_type":
        prefix = "-" if direction == "desc" else ""
        return queryset.order_by(
            f"{prefix}recording_type__name",
            "name",
            "experiment_id",
        )

    order_by_field = sort if direction == "asc" else f"-{sort}"
    return queryset.order_by(order_by_field, "experiment_id")


def projects_page(request):
    status = request.GET.get("status", "active")

    if status not in {"active", "inactive"}:
        status = "active"

    sort = request.GET.get("sort", "name")
    direction = request.GET.get("direction", "asc")

    if direction not in {"asc", "desc"}:
        direction = "asc"

    if sort not in project_page_sortable_fields():
        sort = "name"

    filter_values = read_filter_values(request.GET, PROJECT_FILTER_SPECS)
    projects = Project.objects.filter(
        active=(status == "active"),
        is_service=False,
    ).prefetch_related("members__appearance")
    projects = apply_filter_specs(projects, PROJECT_FILTER_SPECS, filter_values)
    if filter_values["mine"] == "1":
        projects = projects.filter(Q(owner=request.user) | Q(members=request.user))
    projects = projects.distinct().annotate(
        current_experiment_count=count_subquery(
            Experiment.objects.filter(project=OuterRef("pk"), archived=False),
            "project",
        ),
        archived_experiment_count=count_subquery(
            Experiment.objects.filter(project=OuterRef("pk"), archived=True),
            "project",
        ),
    )
    projects = order_projects_page_queryset(projects, sort, direction)

    paginator = Paginator(projects, 25)
    page_obj = paginator.get_page(request.GET.get("page"))
    query_params = request.GET.copy()
    query_params.pop("page", None)

    return render(
        request,
        "lab/projects_page.html",
        {
            "status": status,
            "project_tabs": [
                {
                    "label": "Active",
                    "url": projects_page_url("active"),
                    "active": status == "active",
                },
                {
                    "label": "Inactive",
                    "url": projects_page_url("inactive"),
                    "active": status == "inactive",
                },
            ],
            "table": build_projects_table(
                page_obj,
                sort,
                direction,
                query_params,
                return_url=request.get_full_path(),
                user=request.user,
            ),
            "filter_form": build_filter_form(
                PROJECT_FILTER_SPECS,
                filter_values,
                hidden_fields=[
                    {"name": "status", "value": status},
                    {"name": "sort", "value": sort},
                    {"name": "direction", "value": direction},
                ],
                clear_url=projects_page_url(status),
            ),
            "has_active_filters": has_active_filters(PROJECT_FILTER_SPECS, filter_values),
            "record_count": build_record_count(page_obj, "project"),
            "pagination": build_pagination(page_obj, query_params),
            "can_add_project": can_create_project(request.user),
        },
    )


def add_project(request):
    if not can_create_project(request.user):
        raise PermissionDenied
    return_url = safe_return_url(request, reverse("lab:projects_page"))

    if request.method == "POST":
        form = ProjectForm(request.POST)

        if form.is_valid():
            with track_project_experiment_changes(actor=request.user, source="web") as history:
                project = form.save(commit=False)
                project.created_by = request.user
                project.owner = request.user
                project.save()
                form.save_m2m()
                project.members.add(request.user)
                history.created(project)
            messages.success(
                request,
                f"Project {project.name} was created successfully.",
            )
            return redirect(return_url)
    else:
        form = ProjectForm()

    return render(
        request,
        "lab/add_project.html",
        {
            "form": form,
            "return_url": return_url,
        },
    )


@xframe_options_sameorigin
def edit_project(request, project_pk):
    project = get_object_or_404(Project, pk=project_pk, is_service=False)
    if not can_modify_project(request.user, project):
        raise PermissionDenied
    may_manage_members = can_manage_project_members(request.user, project)
    return_url = safe_return_url(request, reverse("lab:projects_page"))

    if request.method == "POST":
        form = ProjectForm(
            request.POST, instance=project, can_manage_members=may_manage_members,
            actor=request.user,
        )

        if form.is_valid():
            with track_project_experiment_changes(
                actor=request.user,
                source="web",
                records=[project],
            ):
                project = form.save()
            messages.success(
                request,
                f"Project {project.name} was updated successfully.",
            )
            return popup_aware_redirect(request, return_url)
    else:
        form = ProjectForm(
            instance=project, can_manage_members=may_manage_members, actor=request.user,
        )

    return render(
        request,
        "lab/edit_project.html",
        {
            "form": form,
            "project": project,
            "return_url": return_url,
            "creator": project.created_by,
            "owner": project.owner,
        },
    )


def experiments_page(request, project_pk):
    project = get_object_or_404(Project, pk=project_pk)

    if project.is_service:
        return redirect("lab:services_page")

    status = request.GET.get("status", "current")

    if status not in {"current", "archived"}:
        status = "current"

    sort = request.GET.get("sort", "name")
    direction = request.GET.get("direction", "asc")

    if direction not in {"asc", "desc"}:
        direction = "asc"

    if sort not in experiment_page_sortable_fields():
        sort = "name"

    filter_values = read_filter_values(request.GET, EXPERIMENT_FILTER_SPECS)
    experiments = (
        project.experiments
        .select_related(
            "recording_type",
            "created_by",
            "created_by__appearance",
            "project__owner",
            "project__owner__appearance",
        )
        .prefetch_related("members__appearance", "project__members__appearance")
        .filter(archived=(status == "archived"))
    )
    experiments = apply_filter_specs(
        experiments,
        EXPERIMENT_FILTER_SPECS,
        filter_values,
    )
    if filter_values["mine"] == "1":
        experiments = experiments.filter(
            Q(members=request.user)
            | Q(project__members=request.user)
            | Q(project__owner=request.user)
            | Q(created_by=request.user)
        )
    experiments = experiments.distinct().annotate(
        recording_count=count_subquery(
            Recording.objects.filter(experiment=OuterRef("pk")),
            "experiment",
        ),
    )
    experiments = order_experiments_page_queryset(experiments, sort, direction)

    paginator = Paginator(experiments, 25)
    page_obj = paginator.get_page(request.GET.get("page"))
    query_params = request.GET.copy()
    query_params.pop("page", None)

    return render(
        request,
        "lab/experiments_page.html",
        {
            "project": project,
            "status": status,
            "experiment_tabs": [
                {
                    "label": "Current",
                    "url": experiments_page_url(project, "current"),
                    "active": status == "current",
                },
                {
                    "label": "Archived",
                    "url": experiments_page_url(project, "archived"),
                    "active": status == "archived",
                },
            ],
            "has_active_filters": has_active_filters(EXPERIMENT_FILTER_SPECS, filter_values),
            "table": build_experiments_table(
                page_obj,
                sort,
                direction,
                query_params,
                return_url=request.get_full_path(),
                user=request.user,
            ),
            "filter_form": build_filter_form(
                EXPERIMENT_FILTER_SPECS,
                filter_values,
                hidden_fields=[
                    {"name": "status", "value": status},
                    {"name": "sort", "value": sort},
                    {"name": "direction", "value": direction},
                ],
                clear_url=experiments_page_url(project, status),
            ),
            "record_count": build_record_count(page_obj, "experiment"),
            "pagination": build_pagination(page_obj, query_params),
            "can_add_experiment": can_modify_project(request.user, project),
        },
    )


def services_page(request):
    ensure_services_project()

    experiments = (
        Experiment.objects
        .select_related("project", "recording_type")
        .filter(
            project__is_service=True,
            archived=False,
        )
        .order_by("name", "experiment_id")
    )

    return render(
        request,
        "lab/services_page.html",
        {
            "cards": build_service_experiment_cards(experiments),
        },
    )


def add_experiment(request, project_pk):
    project = get_object_or_404(Project, pk=project_pk, is_service=False)
    if not can_modify_project(request.user, project):
        raise PermissionDenied
    return_url = safe_return_url(
        request,
        experiments_page_url(project),
    )

    recording_type_id = request.GET.get("recording_type", "")
    recording_type = (
        RecordingType.objects.filter(pk=recording_type_id, active=True).first()
        if recording_type_id.isdigit()
        else None
    )
    resume_recording = request.GET.get("resume_recording") == "1"

    if request.method == "POST":
        form = ExperimentForm(request.POST)

        if form.is_valid():
            with track_project_experiment_changes(actor=request.user, source="web") as history:
                experiment = form.save(commit=False)
                experiment.project = project
                experiment.created_by = request.user
                experiment.save()
                form.save_m2m()
                experiment.members.add(request.user)
                history.created(experiment)
            messages.success(
                request,
                f"Experiment {experiment.name} was created successfully.",
            )
            if resume_recording:
                return_url = url_with_query_params(
                    return_url,
                    mouse_editor_tab="services",
                    recording_recording_type=experiment.recording_type_id,
                    recording_project=project.pk,
                    recording_experiment=experiment.pk,
                )
            return redirect(return_url)
    else:
        form = ExperimentForm(initial={
            "recording_type_query": recording_type.name,
        } if recording_type else None)

    return render(
        request,
        "lab/add_experiment.html",
        {
            "form": form,
            "project": project,
            "return_url": return_url,
        },
    )


@xframe_options_sameorigin
def edit_experiment(request, project_pk, experiment_pk):
    project = get_object_or_404(Project, pk=project_pk, is_service=False)
    experiment = get_object_or_404(
        Experiment,
        pk=experiment_pk,
        project=project,
    )
    if not can_modify_experiment(request.user, experiment):
        raise PermissionDenied
    may_manage_members = can_manage_experiment_members(request.user, experiment)
    return_url = safe_return_url(
        request,
        experiments_page_url(project),
    )

    if request.method == "POST":
        form = ExperimentForm(
            request.POST, instance=experiment, can_manage_members=may_manage_members,
        )

        if form.is_valid():
            with track_project_experiment_changes(
                actor=request.user,
                source="web",
                records=[experiment],
            ):
                experiment = form.save()
            messages.success(
                request,
                f"Experiment {experiment.name} was updated successfully.",
            )
            return popup_aware_redirect(request, return_url)
    else:
        form = ExperimentForm(
            instance=experiment, can_manage_members=may_manage_members,
        )

    return render(
        request,
        "lab/edit_experiment.html",
        {
            "form": form,
            "project": project,
            "experiment": experiment,
            "return_url": return_url,
            "creator": experiment.created_by,
        },
    )

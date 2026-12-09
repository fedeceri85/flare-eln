'Procedures views and helpers.'

from urllib.parse import urlencode

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import F
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from ..access import can_work_on_protocol, can_work_under_licence, is_administrator
from ..forms import ProcedureCancellationForm, ProcedureEditForm
from ..history import track_procedure_changes
from ..models import (
    Mouse,
    Procedure,
    ProcedureType,
    ProjectLicence,
    Protocol,
    WorkspaceSettings,
)
from ..ui import (
    MOUSE_FILTER_SPECS,
    apply_filter_specs,
    build_filter_form,
    build_pagination,
    build_procedure_matrix_table,
    build_record_count,
    build_table_page_size_control,
    read_filter_values,
    read_table_page_size,
    sortable_fields,
)
from .common import (
    apply_current_year_filter,
    apply_severity_exceeded_filter,
    first_protocol_or_404,
    add_litter_url,
    edit_selected_mice_url,
    licence_references,
    procedure_licence_url,
    procedure_protocol_url,
    protocol_by_number_or_404,
    protocols_for_licence,
    view_selected_mice_url,
    redirect_preserving_query,
    refuse_mice_outside_licences,
    safe_return_url,
    severity_exceeded_filter_enabled,
    show_current_year_enabled,
)


def build_licence_tabs(user, selected_reference):
    """Licence switcher entries: status and whether the user can work there."""
    today = timezone.localdate()
    licences = ProjectLicence.objects.filter(protocols__isnull=False).distinct().order_by("reference")
    tabs = []
    for licence in licences:
        if not licence.active:
            status = "Inactive"
        elif licence.expiry_date and licence.expiry_date < today:
            status = "Expired"
        else:
            status = ""
        tabs.append({
            "reference": licence.reference,
            "title": licence.title,
            "url": procedure_licence_url(licence.reference),
            "active": licence.reference == selected_reference,
            "status": status,
            "workable": can_work_under_licence(user, licence),
        })
    return tabs


def build_protocol_tabs(protocols, selected_protocol, licence_reference):
    return [
        {
            "name": protocol.name,
            "any_licence": protocol.is_licence_independent,
            "url": procedure_protocol_url(protocol, licence_reference),
            "active": selected_protocol is not None and protocol.pk == selected_protocol.pk,
        }
        for protocol in protocols
    ]


def procedure_page(request, licence_reference=None, protocol_number=None):
    all_licence_references = licence_references()

    if not all_licence_references:
        return render(
            request,
            "lab/procedure_page.html",
            {
                "licence_references": all_licence_references,
                "selected_licence_reference": None,
                "protocols": Protocol.objects.none(),
                "selected_protocol": None,
            },
        )

    if licence_reference is None:
        if protocol_number is not None:
            selected_protocol = protocol_by_number_or_404(protocol_number)
            return redirect_preserving_query(
                request,
                procedure_protocol_url(selected_protocol),
            )

        return redirect_preserving_query(
            request,
            procedure_licence_url(all_licence_references[0]),
        )

    if licence_reference not in all_licence_references:
        raise Http404("No protocol matches the given query.")

    protocols = protocols_for_licence(licence_reference)

    if protocol_number is None:
        selected_protocol = first_protocol_or_404(protocols)
    else:
        selected_protocol = protocol_by_number_or_404(
            protocol_number,
            licence_reference=licence_reference,
        )

    sort = request.GET.get("sort", "date_added")
    direction = request.GET.get("direction", "desc")

    if direction not in {"asc", "desc"}:
        direction = "desc"

    if sort not in sortable_fields():
        sort = "date_added"

    order_by_field = sort if direction == "asc" else f"-{sort}"
    filter_values = read_filter_values(request.GET, MOUSE_FILTER_SPECS)
    current_year = timezone.localdate().year
    can_add_animals = can_work_on_protocol(request.user, selected_protocol)

    mice = (
        Mouse.objects
        .filter(protocol=selected_protocol)
        .select_related("protocol", "added_by", "added_by__appearance")
        .prefetch_related(
            "procedures__procedure_type",
            "procedures__performed_by__appearance",
        )
    )

    mice = apply_filter_specs(mice, MOUSE_FILTER_SPECS, filter_values)

    if show_current_year_enabled(filter_values):
        mice = apply_current_year_filter(mice, current_year)

    if severity_exceeded_filter_enabled(filter_values):
        mice = apply_severity_exceeded_filter(mice)

    procedure_types = (
        ProcedureType.objects
        .filter(
            procedures__mouse__in=mice,
            procedures__cancelled_at__isnull=True,
        )
        .distinct()
        .order_by("name")
    )

    if sort in {"date_added", "protocol_start_date"}:
        date_order = F(sort).desc(nulls_last=True) if direction == "desc" else F(sort).asc(nulls_last=True)
        mice = mice.order_by(date_order, "mouse_id")
    else:
        mice = mice.order_by(order_by_field, "mouse_id")

    page_size = read_table_page_size(request.GET)
    paginator = Paginator(mice, page_size)

    page_obj = paginator.get_page(request.GET.get("page"))
    query_params = request.GET.copy()
    query_params.pop("page", None)

    context = {
        "licence_references": all_licence_references,
        "licence_tabs": build_licence_tabs(request.user, licence_reference),
        "protocol_tabs": build_protocol_tabs(protocols, selected_protocol, licence_reference),
        # Every licence is workable for Administrators, so the marker adds nothing.
        "show_workable_licences": not is_administrator(request.user),
        "selected_licence_reference": licence_reference,
        "protocols": protocols,
        "selected_protocol": selected_protocol,
        "add_animals_url": add_litter_url(selected_protocol, licence_reference),
        "can_add_animals": can_add_animals,
        "view_selected_url": view_selected_mice_url(selected_protocol, licence_reference),
        "table": build_procedure_matrix_table(
            page_obj,
            procedure_types,
            sort,
            direction,
            query_params,
            separate_by_dob=WorkspaceSettings.singleton().separate_animals_by_dob,
            add_procedure_url=(
                edit_selected_mice_url(selected_protocol, licence_reference)
                if can_add_animals else None
            ),
        ),
        "filter_form": build_filter_form(
            MOUSE_FILTER_SPECS,
            filter_values,
            hidden_fields=[
                {"name": "sort", "value": sort},
                {"name": "direction", "value": direction},
                {"name": "per_page", "value": page_size},
            ],
            clear_url=procedure_protocol_url(selected_protocol, licence_reference),
        ),
        "current_year": current_year,
        "record_count": build_record_count(page_obj, "animal"),
        "pagination": build_pagination(page_obj, query_params),
        "page_size_control": build_table_page_size_control(
            request.GET,
            page_size,
        ),
    }

    return render(
        request,
        "lab/procedure_page.html",
        context,
    )


def edit_mouse_procedure(request, mouse_pk, procedure_pk):
    mouse = get_object_or_404(
        Mouse.objects.select_related("protocol__licence"),
        pk=mouse_pk,
    )
    procedure = get_object_or_404(
        Procedure.objects.select_related("procedure_type", "performed_by", "performed_by__appearance"),
        pk=procedure_pk,
        mouse=mouse,
    )
    fallback_url = (
        procedure_protocol_url(mouse.protocol)
        if mouse.protocol_id
        else reverse("lab:procedure_page")
    )
    return_url = safe_return_url(request, fallback_url)
    refusal = refuse_mice_outside_licences(request, [mouse], return_url, "edit procedures for")
    if refusal:
        return refusal
    edit_mouse_url = reverse("lab:edit_mouse", args=[mouse.pk])
    cancel_url = f"{edit_mouse_url}?{urlencode({'return_url': return_url, 'mouse_editor_tab': 'procedures'})}"

    if request.method == "POST":
        saved = False
        with track_procedure_changes(
            actor=request.user,
            source="web",
            procedures=[procedure],
        ):
            form = ProcedureEditForm(request.POST, instance=procedure, actor=request.user)
            if form.is_valid():
                form.save()
                saved = True

        if saved:
            messages.success(
                request,
                f"Procedure was updated for animal {mouse.mouse_id}.",
            )
            return redirect(cancel_url)
    else:
        form = ProcedureEditForm(instance=procedure, actor=request.user)

    return render(
        request,
        "lab/edit_mouse_procedure.html",
        {
            "form": form,
            "mouse": mouse,
            "procedure": procedure,
            "cancellation_form": ProcedureCancellationForm(),
            "return_url": return_url,
            "cancel_url": cancel_url,
        },
    )


@require_POST
def cancel_mouse_procedure(request, mouse_pk, procedure_pk):
    mouse = get_object_or_404(Mouse.objects.select_related("protocol__licence"), pk=mouse_pk)
    fallback_url = (
        procedure_protocol_url(mouse.protocol)
        if mouse.protocol_id
        else reverse("lab:procedure_page")
    )
    return_url = safe_return_url(request, fallback_url)
    refusal = refuse_mice_outside_licences(request, [mouse], return_url, "cancel procedures for")
    if refusal:
        return refusal
    cancellation_form = ProcedureCancellationForm(request.POST)
    if not cancellation_form.is_valid():
        messages.error(request, "Enter a reason before cancelling this procedure.")
        edit_url = reverse("lab:edit_mouse_procedure", args=[mouse.pk, procedure_pk])
        return redirect(f"{edit_url}?{urlencode({'return_url': return_url})}")
    with transaction.atomic():
        procedure = get_object_or_404(
            Procedure.objects.select_for_update().select_related("procedure_type"),
            pk=procedure_pk,
            mouse=mouse,
        )
        reason = cancellation_form.cleaned_data["cancellation_reason"]
        with track_procedure_changes(
            actor=request.user,
            source="web",
            procedures=[procedure],
        ) as history:
            history.cancelled(procedure, reason)
            procedure.cancelled_at = timezone.now()
            procedure.cancelled_by = request.user
            procedure.cancellation_reason = reason
            procedure.save(update_fields=["cancelled_at", "cancelled_by", "cancellation_reason"])
        procedure_name = str(procedure.procedure_type)

    messages.success(
        request,
        f"Procedure {procedure_name} was cancelled for animal {mouse.mouse_id}.",
    )
    edit_url = reverse("lab:edit_mouse", args=[mouse.pk])
    return redirect(
        f"{edit_url}?{urlencode({'return_url': return_url, 'mouse_editor_tab': 'procedures'})}"
    )


# Compatibility for saved links and integrations; this performs cancellation.
delete_mouse_procedure = cancel_mouse_procedure

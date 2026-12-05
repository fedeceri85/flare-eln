"""Project licence admin: licences, protocols, species and procedure types.

These used to be edited in the Django admin. One config-driven set of views
serves all the tables; each kind lists its model, form and table columns.
"""
from datetime import date

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Count
from django.db.models.deletion import ProtectedError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from ..access import can_manage_project_licences
from ..forms.settings import ProcedureTypeForm, ProjectLicenceForm, ProtocolForm, SpeciesForm
from ..models import ProcedureType, ProjectLicence, Protocol, Species
from ..user_display import user_display_name
from .settings import save_settings_form


LICENCE_TABLES = {
    "licences": {
        "model": ProjectLicence,
        "form": ProjectLicenceForm,
        "form_takes_actor": True,
        "title": "Licences",
        "singular": "licence",
        "description": "Project licences, their managers, members and expiry. Lab managers edit the licences they manage. Mark an expired licence inactive instead of deleting it.",
        "ordering": ("reference",),
        "usage": ("protocols", "protocol"),
        "select_related": ("manager",),
        "prefetch_related": ("members",),
        "columns": (
            ("Reference", "reference"),
            ("Title", "title"),
            ("Manager", "manager_name"),
            ("Members", "member_count"),
            ("Expiry date", "expiry_date"),
            ("Active", "active"),
        ),
        "in_use": "Protocols belong to this licence. Mark it inactive instead, or move its protocols first.",
    },
    "protocols": {
        "model": Protocol,
        "form": ProtocolForm,
        "form_takes_actor": True,
        "select_related": ("licence",),
        "title": "Protocols",
        "singular": "protocol",
        "description": "Licence references, protocol numbers, maximum severity and whether regulated procedures are allowed. You can edit protocols on licences you manage and protocols for any licence.",
        "ordering": ("licence__reference", "protocol_number"),
        "usage": ("mice", "animal"),
        "columns": (
            ("Licence", "licence_label"),
            ("Protocol", "protocol_number"),
            ("Name", "name"),
            ("Max severity", "get_max_severity_display"),
            ("Regulated procedures", "allows_regulated_procedures"),
        ),
        "in_use": "Animals are assigned to this protocol. Move them to another protocol before deleting it.",
    },
    "species": {
        "model": Species,
        "form": SpeciesForm,
        "title": "Species",
        "singular": "species",
        "description": "Species available for lines and crossings. Retire a species by unchecking Active.",
        "ordering": ("name",),
        "usage": ("lines", "line"),
        "columns": (("Name", "name"), ("Active", "active")),
        "in_use": "Lines or crossings use this species. Uncheck Active to retire it instead.",
    },
    "procedure-types": {
        "model": ProcedureType,
        "form": ProcedureTypeForm,
        "title": "Procedure types",
        "singular": "procedure type",
        "description": "Procedure names offered when recording procedures on animals.",
        "ordering": ("name",),
        "usage": ("procedures", "procedure record"),
        "columns": (("Name", "name"), ("Description", "description")),
        "in_use": "Procedure records use this type, so it cannot be deleted.",
    },
}


def _table(kind):
    config = LICENCE_TABLES.get(kind)
    if config is None:
        raise Http404("Unknown project licence table.")
    return config


def _require(user, record=None):
    if not can_manage_project_licences(user, record):
        raise PermissionDenied


def project_licence_admin(request):
    _require(request.user)
    items = [
        {"title": config["title"], "description": config["description"],
         "url": reverse("lab:licence_table", args=[kind])}
        for kind, config in LICENCE_TABLES.items()
    ]
    return render(request, "lab/project_licence_admin.html", {"items": items})


def _cell(record, attribute):
    if attribute == "manager_name":
        return user_display_name(record.manager) if record.manager_id else "—"
    if attribute == "member_count":
        return len(record.members.all())
    value = getattr(record, attribute)
    value = value() if callable(value) else value
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    return value if value not in (None, "") else "—"


def licence_table(request, kind):
    config = _table(kind)
    _require(request.user)
    relation, label = config["usage"]
    records = (
        config["model"].objects
        .select_related(*config.get("select_related", ()))
        .prefetch_related(*config.get("prefetch_related", ()))
        .annotate(usage_count=Count(relation, distinct=True))
        .order_by(*config["ordering"])
    )
    rows = [{
        "record": record,
        "cells": [_cell(record, attribute) for _, attribute in config["columns"]],
        "usage": f"{record.usage_count} {label}{'' if record.usage_count == 1 else 's'}",
        "can_edit": can_manage_project_licences(request.user, record),
    } for record in records]
    return render(request, "lab/licence_table.html", {
        "licence_kind": kind, "licence_config": config, "rows": rows,
        "headers": [header for header, _ in config["columns"]],
    })


def edit_licence_item(request, kind, pk=None):
    config = _table(kind)
    record = get_object_or_404(config["model"], pk=pk) if pk is not None else None
    _require(request.user, record)
    form_kwargs = {"actor": request.user} if config.get("form_takes_actor") else {}
    form = config["form"](request.POST if request.method == "POST" else None, instance=record, **form_kwargs)
    parent_url = reverse("lab:licence_table", args=[kind])
    response = save_settings_form(request, form, parent_url)
    return response or render(request, "lab/settings_form.html", {
        "form": form,
        "title": f"Edit {config['singular']}" if record else f"Add {config['singular']}",
        "parent_url": parent_url,
        "licence_kind": kind, "licence_config": config,
    })


def delete_licence_item(request, kind, pk):
    config = _table(kind)
    record = get_object_or_404(config["model"], pk=pk)
    _require(request.user, record)
    error = None
    if request.method == "POST":
        try:
            record.delete()
        except ProtectedError:
            error = config["in_use"]
        else:
            messages.success(request, f"{config['singular'].capitalize()} deleted.")
            return redirect("lab:licence_table", kind)
    return render(request, "lab/licence_delete.html", {
        "licence_kind": kind, "licence_config": config, "record": record, "error": error,
    })

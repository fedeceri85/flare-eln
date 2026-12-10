from datetime import date
from urllib.parse import urlencode

from django.http import QueryDict
from django.db.models import Count
from django.urls import reverse
from django.template.defaultfilters import linebreaksbr
from django.utils.dateparse import parse_date
from django.utils.html import format_html, format_html_join

from .models import (
    Mouse,
    RecordingDocument,
    RecordingField,
    RecordingImage,
    format_postnatal_age,
    genotype_category_labels,
)
from .user_display import (
    procedure_user_tag_html,
    recording_user_value_html,
    user_search_q,
    user_tag_html,
    user_tags_html,
)


EMPTY_VALUE = format_html("&mdash;")
DEFAULT_TABLE_PAGE_SIZE = 25
TABLE_PAGE_SIZE_CHOICES = [25, 50, 100, 150, 200]


CROSSING_FILTER_AUTOCOMPLETE = {
    "url_name": "lab:crossing_lookup",
    "value_key": "display_name",
    "label_key": "label",
}


MOUSE_TABLE_COLUMN_SPECS = [
    {
        "key": "mouse_id",
        "label": "Animal ID",
        "sort": "mouse_id",
        "url": lambda mouse: reverse("lab:animal_summary", args=[mouse.pk]),
        "link_class": "mouse-link",
        "cell_class": "mouse-id-cell",
    },
    {
        "key": "date_added",
        "label": "Date added",
        "sort": "date_added",
        "format": "date",
        "cell_class": "date-cell",
    },
    {
        "key": "added_by",
        "label": "Added by",
        "sort": "added_by__username",
        "format": "procedure_user_tag",
        "cell_class": "initials-cell",
    },
    {
        "key": "date_of_birth",
        "label": "DOB",
        "sort": "date_of_birth",
        "format": "date",
        "cell_class": "date-cell",
    },
    # {
    #     "key": "breeding_pair",
    #     "label": "Breeding pair",
    #     "sort": "breeding_pair",
    #     "cell_class": "compact-text-cell",
    # },
    {
        "key": "protocol_start_date",
        "label": "Protocol start",
        "sort": "protocol_start_date",
        "format": "date",
        "cell_class": "date-cell",
    },
    # {
    #     "key": "sex",
    #     "label": "Sex",
    #     "sort": "sex",
    #     "cell_class": "tiny-cell",
    # },
    {
        "key": "genetics_genotype_display",
        "label": "Genotype",
        "sort": "genotype",
        "cell_class": "genotype-text-cell",
    },
    # {
    #     "key": "crossing",
    #     "label": "Crossing/type",
    #     "sort": "crossing",
    #     "format": "crossing_type_summary",
    #     "cell_class": "compact-text-cell",
    # },
    {
        "key": "status",
        "label": "Status",
        "sort": "status",
        "cell_class": "status-cell",
    },
    {   "key": "cull_date",
        "label": "Cull date",
        "sort": "cull_date",
        "format": "date",
        "cell_class": "date-cell",
     },
    {
        "key": "get_severity_display",
        "label": "Severity",
        "sort": "severity",
        "cell_class": "severity-cell",
        "format": "severity_status",
    },
    {
        "key": "notes",
        "label": "Notes",
        "sort": "notes",
        "format": "linebreaks",
        "cell_class": "notes-cell",
    },
]


MICE_PAGE_TABLE_COLUMN_SPECS = [
    {
        "key": "mouse_id",
        "label": "Animal ID",
        "sort": "mouse_id",
        "url": lambda mouse: reverse("lab:animal_summary", args=[mouse.pk]),
        "link_class": "mouse-link",
        "cell_class": "mouse-id-cell",
    },
    {
        "key": "date_added",
        "label": "Date added",
        "sort": "date_added",
        "format": "date",
        "cell_class": "date-cell",
    },
    {
        "key": "added_by",
        "label": "Added by",
        "sort": "added_by__username",
        "format": "procedure_user_tag",
        "cell_class": "initials-cell",
    },
    {
        "key": "genetics_genotype_display",
        "label": "Genotype",
        "sort": "genotype",
        "cell_class": "compact-text-cell",
    },
    {
        "key": "colour",
        "label": "Colour",
        "sort": "colour",
        "cell_class": "compact-text-cell",
    },
    {
        "key": "get_sex_display",
        "label": "Sex",
        "sort": "sex",
        "cell_class": "tiny-cell",
    },
    {
        "key": "status",
        "label": "Status",
        "sort": "status",
        "cell_class": "status-cell",
    },
    {
        "key": "date_of_birth",
        "label": "DOB",
        "sort": "date_of_birth",
        "format": "date",
        "cell_class": "date-cell",
    },
    {
        "key": "cull_date",
        "label": "Cull date",
        "sort": "cull_date",
        "format": "date",
        "cell_class": "date-cell",
    },
    {
        "key": "protocol",
        "label": "Protocol",
        "sort": "protocol",
        "cell_class": "compact-text-cell",
    },
]


PROJECT_TABLE_COLUMN_SPECS = [
    {
        "key": "name",
        "label": "Name",
        "sort": "name",
        "url": lambda project: reverse("lab:experiments_page", args=[project.pk]),
        "link_class": "drilldown-link",
        "title": "Open this project's experiments",
        "cell_class": "compact-text-cell",
    },
    {
        "key": "member_users",
        "label": "Members",
        "format": "user_tags",
        "cell_class": "compact-text-cell",
    },
    {
        "key": "description",
        "label": "Description",
        "sort": "description",
        "format": "linebreaks",
        "cell_class": "notes-cell",
    },
    {
        "key": "start_date",
        "label": "Start Date",
        "sort": "start_date",
        "format": "date",
        "cell_class": "date-cell",
    },
    {
        "key": "end_date",
        "label": "End Date",
        "sort": "end_date",
        "format": "date",
        "cell_class": "date-cell",
    },
]


PROJECT_FILTER_SPECS = [
    {
        "name": "name",
        "label": "Name",
        "type": "text",
        "lookup": "name__icontains",
        "placeholder": "Type project name",
    },
    {
        "name": "member",
        "label": "Member",
        "type": "text",
        "filter": lambda queryset, value: queryset.filter(
            user_search_q(value, "members", "owner")
        ),
        "placeholder": "Name, surname or login name",
    },
    {
        "name": "mine",
        "label": "Show only my projects",
        "type": "checkbox",
        "default": "0",
        "checkbox_value": "1",
        "unchecked_value": "0",
    },
]


EXPERIMENT_TABLE_COLUMN_SPECS = [
    {
        "key": "name",
        "label": "Name",
        "sort": "name",
        "url": lambda experiment: reverse(
            "lab:recordings_page",
            args=[experiment.project_id, experiment.pk],
        ),
        "link_class": "drilldown-link",
        "title": "Open this experiment's recordings",
        "cell_class": "compact-text-cell",
    },
    {
        "key": "recording_type",
        "label": "Type",
        "sort": "recording_type",
        "cell_class": "compact-text-cell",
    },
    {
        "key": "effective_member_users",
        "label": "Members",
        "format": "user_tags",
        "cell_class": "compact-text-cell",
    },
    {
        "key": "description",
        "label": "Description",
        "sort": "description",
        "format": "linebreaks",
        "cell_class": "notes-cell",
    },
    {
        "key": "start_date",
        "label": "Start Date",
        "sort": "start_date",
        "format": "date",
        "cell_class": "date-cell",
    },
    {
        "key": "end_date",
        "label": "End Date",
        "sort": "end_date",
        "format": "date",
        "cell_class": "date-cell",
    },
]


def _date_filter(lookup):
    """Filter on a date field, ignoring values that are not valid dates."""
    def apply(queryset, value):
        parsed = parse_date(value)
        return queryset.filter(**{lookup: parsed}) if parsed else queryset
    return apply


EXPERIMENT_FILTER_SPECS = [
    {
        "name": "name",
        "label": "Name",
        "type": "text",
        "lookup": "name__icontains",
        "placeholder": "Type experiment name",
    },
    {
        "name": "member",
        "label": "Member",
        "type": "text",
        # The same people as the Members column: project and experiment
        # members, the project owner and the experiment's creator.
        "filter": lambda queryset, value: queryset.filter(
            user_search_q(
                value, "members", "project__members", "project__owner", "created_by",
            )
        ),
        "placeholder": "Name, surname or login name",
    },
    {
        "name": "type",
        "label": "Type",
        "type": "text",
        "lookup": "recording_type__name__icontains",
        "placeholder": "Type recording type",
    },
    {
        "name": "description",
        "label": "Description",
        "type": "text",
        "lookup": "description__icontains",
        "placeholder": "Type description",
    },
    {
        "name": "started_from",
        "label": "Started from",
        "type": "date",
        "filter": _date_filter("start_date__gte"),
    },
    {
        "name": "started_to",
        "label": "Started until",
        "type": "date",
        "filter": _date_filter("start_date__lte"),
    },
    {
        "name": "mine",
        "label": "Show only my experiments",
        "type": "checkbox",
        "default": "0",
        "checkbox_value": "1",
        "unchecked_value": "0",
    },
]


RECORDING_FILTER_SPECS = [
    {
        "name": "date_from",
        "label": "Start date",
        "type": "date",
    },
    {
        "name": "date_to",
        "label": "End date",
        "type": "date",
    },
    {
        "name": "age_from",
        "label": "Min age (days)",
        "type": "number",
        "placeholder": "Postnatal day, e.g. 30",
    },
    {
        "name": "age_to",
        "label": "Max age (days)",
        "type": "number",
        "placeholder": "Postnatal day, e.g. 90",
    },
    {
        "name": "mouse",
        "label": "Animal",
        "type": "text",
        "lookup": "mice__mouse_id__icontains",
        "placeholder": "Type animal ID",
    },
    {
        "name": "crossing",
        "label": "Crossing",
        "type": "text",
        "placeholder": "Type crossing",
        "autocomplete": CROSSING_FILTER_AUTOCOMPLETE,
    },
    {
        "name": "genotype",
        "label": "Genotype",
        "type": "text",
        "placeholder": "Type genotype",
    },
    {
        "name": "notes",
        "label": "Notes",
        "type": "text",
        "lookup": "notes__icontains",
        "placeholder": "Type notes",
    },
]


MOUSE_FILTER_SPECS = [

    {
        "name": "mouse_id",
        "label": "Animal ID",
        "type": "text",
        "lookup": "mouse_id__icontains",
        "placeholder": "e.g. M123",
    },
    {
        "name": "added_by",
        "label": "Added by",
        "type": "text",
        "lookup": "added_by__username__icontains",
        "placeholder": "Search username",
    },
    {
        "name": "dob",
        "label": "DOB",
        "type": "date",
        "lookup": "date_of_birth",
    },
    {
        "name": "protocol_start",
        "label": "Protocol start",
        "type": "date",
        "lookup": "protocol_start_date",
    },
    # {
    #     "name": "sex",
    #     "label": "Sex",
    #     "type": "select",
    #     "lookup": "sex__iexact",
    #     "choices": [("", "All"), *Mouse.SEX_CHOICES],
    # },
    {
        "name": "genotype",
        "label": "Genotype",
        "type": "text",
        "lookup": "genotype__icontains",
        "placeholder": "Type genotype",
    },
    {
        "name": "crossing",
        "label": "Crossing",
        "type": "text",
        "lookup": "crossing__icontains",
        "placeholder": "Type crossing",
        "autocomplete": CROSSING_FILTER_AUTOCOMPLETE,
    },
    {
        "name": "notes",
        "label": "Notes",
        "type": "text",
        "lookup": "notes__icontains",
        "placeholder": "Search animal notes",
    },
    {
        "name": "show_current_year",
        "label": "Show only current year",
        "type": "checkbox",
        "default": "0",
        "checkbox_value": "1",
        "unchecked_value": "0",
    },
    {
        "name": "severity_exceeded",
        "label": "Severity exceeded",
        "type": "select",
        "choices": [
            ("", "All"),
            ("1", "Exceeded only"),
        ],
    },
]


def build_mice_page_filter_specs():
    return [
        {
            "name": "mouse_id",
            "label": "Animal ID",
            "type": "text",
            "lookup": "mouse_id__icontains",
            "placeholder": "e.g. M123",
        },
        {
            "name": "genotype",
            "label": "Genotype",
            "type": "text",
            "lookup": "genotype__icontains",
            "placeholder": "Type genotype",
        },
        {
            "name": "sex",
            "label": "Sex",
            "type": "select",
            "lookup": "sex__iexact",
            "choices": [("", "All"), *Mouse.SEX_CHOICES],
        },
        {
            "name": "status",
            "label": "Status",
            "type": "text",
            "lookup": "status__icontains",
            "placeholder": "Type status",
        },
        {
            "name": "dob",
            "label": "DOB",
            "type": "date",
            "lookup": "date_of_birth",
        },
        {
            "name": "cull_date",
            "label": "Cull date",
            "type": "date",
            "lookup": "cull_date",
        },
    ]


RECORDINGS_PAGE_LEADING_COLUMN_SPECS = [
    {"key": "recording_date", "sort": "recording_date", "label": "Date", "format": "date", "cell_class": "recording-date-cell"},
    {
        "key": "owner",
        "sort": "owner",
        "label": "Added by",
        "format": "procedure_user_tag",
        "cell_class": "recording-owner-cell",
    },
    {
        "key": "mice",
        "sort": "mice",
        "label": "Animals",
        "format": "recording_mice",
        "cell_class": "recording-animals-cell",
    },
]
RECORDINGS_PAGE_GENETICS_COLUMN_SPECS = [
    {
        "key": "crossing",
        "sort": "crossing",
        "label": "Crossing",
        "format": "recording_crossing",
        "cell_class": "recording-crossing-cell",
    },
    {
        "key": "genotype",
        "label": "Genotype",
        "format": "recording_genotype",
        "cell_class": "recording-genotype-cell",
    },
]


RECORDINGS_PAGE_TRAILING_COLUMN_SPECS = [
    {
        "key": "data_paths",
        "label": "Recording Paths",
        "sort": "data_paths",
        "format": "recording_paths",
        "cell_class": "path-cell",
    },
    {"key": "notes", "sort": "notes", "label": "Notes", "format": "linebreaks", "cell_class": "notes-cell"},
]


def experiment_recordings_url(recording):
    return reverse(
        "lab:recordings_page",
        args=[recording.experiment.project_id, recording.experiment_id],
    )


def selected_recording_url(recording):
    query = urlencode({"selected_recording": recording.pk})
    return f"{experiment_recordings_url(recording)}?{query}#recording-{recording.pk}"


def read_filter_values(query_params, filter_specs):
    values = {}

    for spec in filter_specs:
        value = query_params.get(
            spec["name"],
            spec.get("default", ""),
        )
        values[spec["name"]] = str(value).strip()

    return values


def apply_filter_specs(queryset, filter_specs, values):
    for spec in filter_specs:
        lookup = spec.get("lookup")
        value = values.get(spec["name"])

        if lookup and value:
            queryset = queryset.filter(**{lookup: value})
        elif spec.get("filter") and value:
            queryset = spec["filter"](queryset, value)

    return queryset


def has_active_filters(filter_specs, values):
    """Whether any filter differs from its default (an unticked box is "0")."""
    return any(
        values.get(spec["name"], "") not in {"", str(spec.get("default", ""))}
        for spec in filter_specs
    )


def build_filter_form(filter_specs, values, hidden_fields=None, clear_url=None):
    fields = []
    has_autocomplete = False

    for spec in filter_specs:
        value = values.get(spec["name"], "")
        field = {
            "id": f"filter-{spec['name'].replace('_', '-')}",
            "name": spec["name"],
            "label": spec["label"],
            "type": spec["type"],
            "value": value,
            "placeholder": spec.get("placeholder", ""),
        }

        autocomplete = spec.get("autocomplete")

        if autocomplete:
            autocomplete_url = autocomplete.get("url")

            if not autocomplete_url:
                autocomplete_url = reverse(autocomplete["url_name"])

            field["autocomplete"] = {
                "url": autocomplete_url,
                "value_key": autocomplete.get("value_key", "value"),
                "label_key": autocomplete.get("label_key", "label"),
            }
            has_autocomplete = True

        if spec["type"] == "checkbox":
            field["checked"] = value not in {"", "0", "false", "False", "off"}
            field["checkbox_value"] = spec.get("checkbox_value", "1")
            field["unchecked_value"] = spec.get("unchecked_value", "0")
        elif spec["type"] == "select":
            field["choices"] = [
                {
                    "value": choice_value,
                    "label": choice_label,
                    "selected": str(choice_value) == str(value),
                }
                for choice_value, choice_label in spec["choices"]
            ]

        fields.append(field)

    return {
        "fields": fields,
        "hidden_fields": hidden_fields or [],
        "clear_url": clear_url,
        "has_autocomplete": has_autocomplete,
    }


def read_table_page_size(query_params):
    try:
        page_size = int(query_params.get("per_page", DEFAULT_TABLE_PAGE_SIZE))
    except (TypeError, ValueError):
        return DEFAULT_TABLE_PAGE_SIZE

    if page_size not in TABLE_PAGE_SIZE_CHOICES:
        return DEFAULT_TABLE_PAGE_SIZE

    return page_size


def build_table_page_size_control(query_params, current_page_size):
    preserved_params = query_params.copy()
    preserved_params.pop("page", None)
    preserved_params.pop("per_page", None)
    hidden_fields = [
        {
            "name": name,
            "value": value,
        }
        for name, values in preserved_params.lists()
        for value in values
    ]

    return {
        "name": "per_page",
        "label": "Rows",
        "current": current_page_size,
        "hidden_fields": hidden_fields,
        "options": [
            {
                "value": page_size,
                "label": str(page_size),
                "selected": page_size == current_page_size,
            }
            for page_size in TABLE_PAGE_SIZE_CHOICES
        ],
    }


def build_needs_attention_card():
    from .lab_checks import count_problem_animals

    count = count_problem_animals()
    return {
        "title": "Needs attention",
        "icon": "attention",
        "accent": "attention" if count else "",
        "description": (
            f"{count} animal{'' if count == 1 else 's'} with lab book problems to fix."
            if count else "No lab book problems found."
        ),
        "url": reverse("lab:lab_checks"),
    }


def build_home_cards(user=None):
    from .access import can_manage_lines_crossings, is_researcher

    cards = [
        {
            "title": "Experimental animals and procedures",
            "icon": "animals",
            "description": "View animals by licence and protocol and manage animal procedures.",
            "url": reverse("lab:procedure_page"),
        },
        {
            "title": "Projects",
            "icon": "project",
            "accent": "project",
            "description": (
                "Browse projects, experiments and associated recordings."
            ),
            "url": reverse("lab:projects_page"),
        },
        {
            "title": "Services",
            "icon": "services",
            "description": "Experiments and data for the whole lab.",
            "url": reverse("lab:services_page"),
        },
        {
            "title": "Reports",
            "icon": "reports",
            "description": "Generate reports on animals, procedures and recordings.",
            "url": reverse("lab:reports_page"),
        },
        build_needs_attention_card(),
    ]

    if user and user.is_authenticated:
        may_manage_catalogue = can_manage_lines_crossings(user)
        cards.append(
            {
                "title": "Lines & Crossings",
                "icon": "lines",
                "description": (
                    f"{'Manage' if may_manage_catalogue else 'Browse'} species, "
                    "lines and approved genetic crossings."
                ),
                "url": reverse("lab:lines_crossings_page"),
            }
        )
        if is_researcher(user):
            cards.append({
                "title": "Settings",
                "icon": "settings",
                "description": "Manage spreadsheet import templates and workspace settings.",
                "url": reverse("lab:settings_page"),
            })

    return cards


def build_procedure_matrix_table(
    mice,
    procedure_types,
    current_sort,
    current_direction,
    query_params,
    separate_by_dob=False,
    add_procedure_url=None,
):
    """``add_procedure_url`` is the protocol's animal editor; when given, an
    empty procedure cell links there with its procedure type preselected."""
    procedure_types = list(procedure_types)
    mice = list(mice)
    dob_index = None
    if separate_by_dob and current_sort in {"date_added", "date_of_birth"}:
        distinct_dobs = sorted({mouse.date_of_birth for mouse in mice if mouse.date_of_birth})
        if distinct_dobs:
            dob_index = {dob: position % 8 for position, dob in enumerate(distinct_dobs)}
    columns = [
        {
            "class": "select-cell",
            "header_checkbox": {
                "aria_label": "Select all animals",
            },
        },
        *build_sortable_columns(
            MOUSE_TABLE_COLUMN_SPECS,
            current_sort,
            current_direction,
            query_params,
        ),
        *[
            {
                "label": procedure_type.name,
                "class": "procedure-cell",
            }
            for procedure_type in procedure_types
        ],
    ]

    rows = []

    for mouse in mice:
        procedures_by_type = {}

        for procedure in mouse.procedures.all():
            procedures_by_type.setdefault(
                procedure.procedure_type_id,
                [],
            ).append(procedure)
        cells = [
            {
                "class": "select-cell",
                "checkbox": {
                    "name": "selected_mouse",
                    "value": mouse.pk,
                    "aria_label": f"Select {mouse.mouse_id}",
                },
            },
            *[
                build_cell(mouse, spec)
                for spec in MOUSE_TABLE_COLUMN_SPECS
            ],
        ]

        procedures_url = (
            reverse("lab:animal_summary", args=[mouse.pk])
            + "?" + urlencode({"mouse_editor_tab": "procedures"})
        )
        for procedure_type in procedure_types:
            procedures = procedures_by_type.get(procedure_type.pk)
            cell = {
                "value": format_procedure_status(procedures),
                "class": "procedure-cell",
            }
            if procedures:
                # Opens the animal summary on its Procedures tab.
                cell["url"] = procedures_url
                cell["link_class"] = "procedure-link"
            elif add_procedure_url:
                # Opens the editor's Procedures tab with this type chosen.
                cell["value"] = format_html(
                    '<span class="empty-mark" aria-hidden="true">&mdash;</span>'
                    '<span class="procedure-add-label" aria-hidden="true">+ Add</span>'
                    '<span class="visually-hidden">Add {} for {}</span>',
                    procedure_type.name,
                    mouse.mouse_id,
                )
                cell["url"] = add_procedure_url + "?" + urlencode({
                    "selected_mouse": mouse.pk,
                    "mouse_editor_tab": "procedures",
                    "procedure_type": procedure_type.pk,
                })
                cell["link_class"] = "procedure-add-link"
            cells.append(cell)

        row = {"cells": cells}
        if dob_index is not None and mouse.date_of_birth in dob_index:
            row["class"] = f"procedures-dob-{dob_index[mouse.date_of_birth]}"
        rows.append(row)

    return {
        "class": "sticky-first procedure-matrix",
        "columns": columns,
        "rows": rows,
        "has_selectable_rows": bool(rows),
        "sticky_header": True,
        "empty_message": "No animals are registered under this protocol.",
    }


def build_mice_table(
    mice,
    current_sort,
    current_direction,
    query_params,
):
    columns = [
        {
            "class": "select-cell",
            "header_checkbox": {
                "aria_label": "Select all animals",
            },
        },
        *build_sortable_columns(
            MICE_PAGE_TABLE_COLUMN_SPECS,
            current_sort,
            current_direction,
            query_params,
        ),
    ]
    rows = []

    for mouse in mice:
        rows.append(
            {
                "cells": [
                    {
                        "class": "select-cell",
                        "checkbox": {
                            "name": "selected_mouse",
                            "value": mouse.pk,
                            "aria_label": f"Select {mouse.mouse_id}",
                        },
                    },
                    *[
                        build_cell(mouse, spec)
                        for spec in MICE_PAGE_TABLE_COLUMN_SPECS
                    ],
                ],
            }
        )

    return {
        "class": "sticky-first mouse-table",
        "columns": columns,
        "rows": rows,
        "has_selectable_rows": bool(rows),
        "empty_message": "No animals match these filters.",
    }


def build_mouse_selector_table(
    mice,
    current_sort,
    current_direction,
    query_params,
    selected_mouse_ids=None,
):
    selected_mouse_ids = set(selected_mouse_ids or [])
    columns = [
        {
            "class": "select-cell",
            "header_checkbox": {
                "aria_label": "Select all animals",
            },
        },
        *build_sortable_columns(
            MICE_PAGE_TABLE_COLUMN_SPECS,
            current_sort,
            current_direction,
            query_params,
        ),
    ]
    rows = []

    for mouse in mice:
        rows.append(
            {
                "cells": [
                    {
                        "class": "select-cell",
                        "checkbox": {
                            "name": "selected_mouse",
                            "value": mouse.pk,
                            "aria_label": f"Select {mouse.mouse_id}",
                            "checked": mouse.pk in selected_mouse_ids,
                        },
                    },
                    *[
                        build_cell(mouse, spec)
                        for spec in MICE_PAGE_TABLE_COLUMN_SPECS
                    ],
                ],
            }
        )

    return {
        "class": "mouse-selector-table",
        "columns": columns,
        "rows": rows,
        "has_selectable_rows": bool(rows),
        "empty_message": "No animals match these filters.",
    }


def drilldown_count_label(count, singular, plural):
    return f"{count} {singular if count == 1 else plural}"


def project_experiments_count_cell(project):
    """Link from a project row to its experiments, saying how many there are.

    The projects page annotates the counts; other callers fall back to a query.
    """
    current = getattr(project, "current_experiment_count", None)
    if current is None:
        current = project.experiments.filter(archived=False).count()
    archived = getattr(project, "archived_experiment_count", None)
    if archived is None:
        archived = project.experiments.filter(archived=True).count()

    url = reverse("lab:experiments_page", args=[project.pk])
    if current:
        label = drilldown_count_label(current, "experiment", "experiments")
    elif archived:
        # Only archived experiments: open the Archived tab, not an empty list.
        label = drilldown_count_label(archived, "archived experiment", "archived experiments")
        url = f"{url}?{urlencode({'status': 'archived'})}"
    else:
        label = "No experiments yet"
    return {
        "value": label,
        "class": "drilldown-count-cell",
        "url": url,
        "link_class": "drilldown-count level-experiment" + ("" if current else " is-empty"),
        "title": "Open this project's experiments",
    }


def experiment_recordings_count_cell(experiment):
    """Link from an experiment row to its recordings, saying how many there are."""
    count = getattr(experiment, "recording_count", None)
    if count is None:
        count = experiment.recordings.count()
    return {
        "value": (
            drilldown_count_label(count, "recording", "recordings")
            if count else "No recordings yet"
        ),
        "class": "drilldown-count-cell",
        "url": reverse(
            "lab:recordings_page",
            args=[experiment.project_id, experiment.pk],
        ),
        "link_class": "drilldown-count level-recording" + ("" if count else " is-empty"),
        "title": "Open this experiment's recordings",
    }


def build_projects_table(
    projects,
    current_sort,
    current_direction,
    query_params,
    return_url=None,
    user=None,
):
    name_column, *other_columns = build_sortable_columns(
        PROJECT_TABLE_COLUMN_SPECS,
        current_sort,
        current_direction,
        query_params,
    )
    columns = [
        name_column,
        {"label": "Experiments", "class": "drilldown-count-cell"},
        *other_columns,
        {
            "label": "Actions",
            "class": "action-cell",
        },
    ]
    rows = []

    for project in projects:
        from .access import can_modify_project
        may_edit = True if user is None else can_modify_project(user, project)
        edit_url = reverse("lab:edit_project", args=[project.pk])

        if return_url:
            edit_url = f"{edit_url}?{urlencode({'return_url': return_url})}"

        name_cell, *other_cells = [
            build_cell(project, spec) for spec in PROJECT_TABLE_COLUMN_SPECS
        ]
        rows.append(
            {
                "cells": [
                    name_cell,
                    project_experiments_count_cell(project),
                    *other_cells,
                    {
                        "value": "Edit",
                        "class": "action-cell",
                        "url": edit_url if may_edit else "",
                        "link_class": "table-row-action",
                    },
                ],
            }
        )

    return {
        "class": "projects-table",
        "columns": columns,
        "rows": rows,
        "empty_message": "No projects match these filters.",
    }


def build_experiments_table(
    experiments,
    current_sort,
    current_direction,
    query_params,
    return_url=None,
    user=None,
):
    name_column, *other_columns = build_sortable_columns(
        EXPERIMENT_TABLE_COLUMN_SPECS,
        current_sort,
        current_direction,
        query_params,
    )
    columns = [
        name_column,
        {"label": "Recordings", "class": "drilldown-count-cell"},
        *other_columns,
        {
            "label": "Actions",
            "class": "action-cell",
        },
    ]
    rows = []

    for experiment in experiments:
        from .access import can_modify_experiment
        may_edit = True if user is None else can_modify_experiment(user, experiment)
        edit_url = reverse(
            "lab:edit_experiment",
            args=[experiment.project_id, experiment.pk],
        )
        if return_url:
            edit_url = f"{edit_url}?{urlencode({'return_url': return_url})}"

        name_cell, *other_cells = [
            build_cell(experiment, spec)
            for spec in EXPERIMENT_TABLE_COLUMN_SPECS
        ]
        rows.append(
            {
                "cells": [
                    name_cell,
                    experiment_recordings_count_cell(experiment),
                    *other_cells,
                    {
                        "value": "Edit",
                        "class": "action-cell",
                        "url": edit_url if may_edit else "",
                        "link_class": "table-row-action",
                    },
                ],
            }
        )

    return {
        "class": "procedure-matrix experiments-table",
        "columns": columns,
        "rows": rows,
        "empty_message": "No experiments match these filters.",
    }


def build_service_experiment_cards(experiments):
    cards = []

    for experiment in experiments:
        description_parts = []

        if experiment.recording_type:
            description_parts.append(str(experiment.recording_type))

        if experiment.description:
            description_parts.append(experiment.description)

        cards.append(
            {
                "title": experiment.name,
                "description": (
                    " | ".join(description_parts)
                    or "Open service records."
                ),
                "url": reverse(
                    "lab:recordings_page",
                    args=[experiment.project_id, experiment.pk],
                ),
            }
        )

    return cards


def visible_recording_columns(specs, recording_type):
    return [spec for spec in specs if not (
        (spec.get("key") == "data_paths" and getattr(recording_type, "hide_data_paths_in_table", False)) or
        (spec.get("key") == "notes" and getattr(recording_type, "hide_notes_in_table", False)) or
        (spec.get("key") == "crossing" and getattr(recording_type, "hide_crossing_in_table", False)) or
        (spec.get("key") == "genotype" and getattr(recording_type, "hide_genotype_in_table", False))
    )]


def recording_attachment_counts(recordings):
    ids = [recording.pk for recording in recordings]
    if not ids:
        return {}
    counts = {recording_id: {"images": total, "documents": 0} for recording_id, total in
        RecordingImage.objects.filter(recording_id__in=ids).values("recording_id")
        .annotate(total=Count("pk")).values_list("recording_id", "total")}
    for recording_id, total in (RecordingDocument.objects.filter(recording_id__in=ids)
            .values("recording_id").annotate(total=Count("pk"))
            .values_list("recording_id", "total")):
        counts.setdefault(recording_id, {"images": 0, "documents": 0})["documents"] = total
    return counts


def recording_animals_cell(
    recording,
    spec,
    *,
    expandable=False,
    genotype_labels=None,
):
    if spec.get("format") != "recording_mice":
        return build_cell(recording, spec, genotype_labels=genotype_labels)

    mice = list(recording.mice(manager="all_objects").all())
    if len(mice) > 1:
        secondary_action = {"value": "Summary" if expandable else "View all", "url": reverse("lab:recording_animals", args=[
            recording.experiment.project_id, recording.experiment_id, recording.pk,
        ])}
        if expandable:
            return {
                "class": spec.get("cell_class", ""),
                "value": format_animal_expand_toggle(recording, len(mice)),
                "secondary_action": secondary_action,
            }

        cell = build_cell(recording, spec, genotype_labels=genotype_labels)
        cell["secondary_action"] = secondary_action
        return cell

    cell = build_cell(recording, spec, genotype_labels=genotype_labels)
    return cell


def recording_attachment_actions(recording, counts):
    url = reverse("lab:recording_images", args=[recording.experiment.project_id, recording.experiment_id, recording.pk])
    image_count = counts.get("images", 0)
    document_count = counts.get("documents", 0)
    # Keep both attachment controls available even when their count is zero.
    # The empty state is visually muted, but remains clickable for uploads.
    return [
        {"value": "Images", "gallery": True, "gallery_tab": "images", "icon": "image",
            "count": image_count, "empty": not image_count, "title": "Open recording images", "url": url},
        {"value": "PDF documents", "gallery": True, "gallery_tab": "documents", "icon": "pdf",
            "count": document_count, "empty": not document_count,
            "title": "Open recording PDF documents", "url": url},
    ]


def build_animal_recording_table(recording_type, recordings, user=None, *, attachment_counts=None):
    """Render the animal summary's recordings like the main recordings table.

    Uses the same data columns and expandable per-animal rows as
    :func:`build_recordings_table`, but without the selection column or
    sortable headers (the summary has no filter state), omits the
    crossing/genotype columns (redundant in the animal summary context),
    and adds a "See in Experiment" shortcut alongside the shared actions.
    """
    recordings = list(recordings)
    attachment_counts = (
        recording_attachment_counts(recordings) if attachment_counts is None else attachment_counts
    )
    leading_specs = visible_recording_columns(RECORDINGS_PAGE_LEADING_COLUMN_SPECS, recording_type)
    genetics_specs = []
    trailing_specs = visible_recording_columns(RECORDINGS_PAGE_TRAILING_COLUMN_SPECS, recording_type)
    display_fields = [
        field
        for field in recording_type.fields.all()
        if field.active and field.display_in_table
    ]
    recording_users = recording_value_users(recordings, display_fields)
    genotype_labels = (
        genotype_category_labels()
        if any(spec.get("format") == "recording_genotype" for spec in genetics_specs)
        else None
    )
    columns = [
        *[{"label": spec["label"], "class": spec.get("cell_class", "")} for spec in [*leading_specs, *genetics_specs]],
        *[{"label": recording_field_label(field), "class": "recording-field-cell"} for field in display_fields],
        *[{"label": spec["label"], "class": spec.get("cell_class", "")} for spec in trailing_specs],
        {"label": "Actions", "class": "action-cell"},
    ]
    rows = []
    for recording in recordings:
        can_modify = recording.can_be_modified_by(user)
        counts = attachment_counts.get(recording.pk, {"images": 0, "documents": 0})
        edit_url = reverse(
            "lab:edit_recording",
            args=[recording.experiment.project_id, recording.experiment_id, recording.pk],
        )
        animal_children = (
            recording_animal_children(
                recording, leading_specs, genetics_specs, display_fields, trailing_specs,
                genotype_labels=genotype_labels, include_select_cell=False,
            )
            if recording.mice(manager="all_objects").count() > 1
            else None
        )
        rows.append(
            {
                "id": f"recording-{recording.pk}",
                "cells": [
                    *[recording_animals_cell(recording, spec, expandable=True, genotype_labels=genotype_labels) for spec in leading_specs],
                    *[build_cell(recording, spec, genotype_labels=genotype_labels) for spec in genetics_specs],
                    *[
                        {
                            "value": format_recording_field_value(
                                recording.values.get(field.key), field.data_type, recording_users,
                            ),
                            "class": "recording-field-cell",
                        }
                        for field in display_fields
                    ],
                    *[build_cell(recording, spec) for spec in trailing_specs],
                    {
                        "class": "action-cell",
                        "actions": [
                            {"value": "See in Experiment", "url": selected_recording_url(recording)},
                            *([{"value": "Edit", "url": edit_url}] if can_modify else []),
                            {"value": "Share", "url": reverse("lab:create_recording_share", args=[recording.pk]), "share": True},
                            *recording_attachment_actions(recording, counts),
                        ],
                    },
                ],
                **({"children": animal_children} if animal_children else {}),
            }
        )
    return {
        "class": "recordings-table",
        "columns": columns,
        "rows": rows,
        "empty_message": f"No {recording_type.display_plural_name.lower()} recorded.",
    }


def build_recordings_table(
    recordings,
    recording_type,
    user=None,
    selected_recording_id=None,
    current_sort="recording_date",
    current_direction="desc",
    query_params=None,
):
    if query_params is None:
        query_params = QueryDict()
    recordings = list(recordings)
    attachment_counts = recording_attachment_counts(recordings)
    trailing_specs = visible_recording_columns(RECORDINGS_PAGE_TRAILING_COLUMN_SPECS, recording_type)
    leading_specs = visible_recording_columns(RECORDINGS_PAGE_LEADING_COLUMN_SPECS, recording_type)
    genetics_specs = visible_recording_columns(RECORDINGS_PAGE_GENETICS_COLUMN_SPECS, recording_type)
    display_fields = []

    if recording_type is not None:
        display_fields = [
            field
            for field in recording_type.fields.all()
            if field.active and field.display_in_table
        ]
    recording_users = recording_value_users(recordings, display_fields)

    columns = [
        {
            "class": "select-cell",
            "header_checkbox": {
                "aria_label": "Select all recordings",
            },
        },
        *build_sortable_columns(
            [
                *leading_specs,
                *genetics_specs,
                *[{"label": recording_field_label(field), "sort": f"field:{field.key}", "cell_class": "recording-field-cell"} for field in display_fields],
                *trailing_specs,
            ],
            current_sort, current_direction, query_params,
        ),
        {"label": "Actions", "class": "action-cell"},
    ]
    rows = []
    genotype_labels = (
        genotype_category_labels()
        if any(spec.get("format") == "recording_genotype" for spec in genetics_specs)
        else None
    )

    for recording in recordings:
        can_modify = recording.can_be_modified_by(user)
        counts = attachment_counts.get(recording.pk, {"images": 0, "documents": 0})
        leading_cells = [
            recording_animals_cell(
                recording,
                spec,
                expandable=True,
                genotype_labels=genotype_labels,
            )
            for spec in leading_specs
        ]
        genetics_cells = [
            build_cell(recording, spec, genotype_labels=genotype_labels)
            for spec in genetics_specs
        ]
        is_selected = recording.pk == selected_recording_id
        edit_url = reverse(
            "lab:edit_recording",
            args=[
                recording.experiment.project_id,
                recording.experiment_id,
                recording.pk,
            ],
        )
        animal_children = (
            recording_animal_children(
                recording,
                leading_specs,
                genetics_specs,
                display_fields,
                trailing_specs,
                genotype_labels=genotype_labels,
            )
            if recording.mice(manager="all_objects").count() > 1
            else None
        )
        rows.append(
            {
                "id": f"recording-{recording.pk}",
                "cells": [
                    {
                        "class": "select-cell",
                        "checkbox": (
                            {
                                "name": "selected_recording",
                                "value": recording.pk,
                                "aria_label": f"Select recording {recording.pk}",
                                "checked": is_selected,
                            }
                        ),
                        "value": "",
                    },
                    *leading_cells,
                    *genetics_cells,
                    *[
                        {
                            "value": format_recording_field_value(
                                recording.values.get(field.key),
                                field.data_type,
                                recording_users,
                            ),
                            "class": "recording-field-cell",
                        }
                        for field in display_fields
                    ],
                    *[
                        build_cell(recording, spec)
                        for spec in trailing_specs
                    ],
                    {
                        "class": "action-cell",
                        "actions": [
                            *([{"value": "Edit", "url": edit_url}] if can_modify else []),
                            {"value": "Share", "url": reverse("lab:create_recording_share", args=[recording.pk]), "share": True},
                            *recording_attachment_actions(recording, counts),
                        ],
                    },
                ],
                **({"children": animal_children} if animal_children else {}),
            }
        )

    return {
        "class": "procedure-matrix recordings-table",
        "columns": columns,
        "rows": rows,
        "has_selectable_rows": any(
            row["cells"][0].get("checkbox")
            for row in rows
        ),
        "sticky_header": True,
        "empty_message": "No recordings match these filters.",
    }


def recording_field_label(field):
    if field.units:
        return f"{field.label} ({field.units})"

    return field.label


def recording_value_users(recordings, fields):
    user_fields = {field.key for field in fields if field.data_type in RecordingField.USER_TYPES}
    ids = {
        value.get("user_id")
        for recording in recordings
        for key, value in recording.values.items()
        if key in user_fields and isinstance(value, dict) and isinstance(value.get("user_id"), int)
    }
    if not ids:
        return {}
    from django.contrib.auth import get_user_model
    return get_user_model().objects.select_related("appearance").in_bulk(ids)


def format_recording_field_value(value, data_type, recording_users=None):
    if value is None or value == "":
        return EMPTY_VALUE

    if data_type == "boolean":
        return "Yes" if value else "No"

    if data_type == "date":
        if isinstance(value, date):
            return value.strftime("%d/%m/%Y")

        try:
            return date.fromisoformat(value).strftime("%d/%m/%Y")
        except (TypeError, ValueError):
            return value

    if data_type in RecordingField.USER_TYPES:
        return recording_user_value_html(
            value, recording_users,
            full_name=data_type == RecordingField.USER_FULLNAME_OR_TEXT,
        )

    return value


def build_record_count(page_obj, noun):
    return {
        "start": page_obj.start_index(),
        "end": page_obj.end_index(),
        "count": page_obj.paginator.count,
        "noun": noun,
    }


def build_pagination(page_obj, query_params):
    if page_obj.paginator.num_pages <= 1:
        return None

    return {
        "number": page_obj.number,
        "num_pages": page_obj.paginator.num_pages,
        "has_previous": page_obj.has_previous(),
        "has_next": page_obj.has_next(),
        "first_url": page_url(query_params, 1),
        "previous_url": (
            page_url(query_params, page_obj.previous_page_number())
            if page_obj.has_previous()
            else ""
        ),
        "next_url": (
            page_url(query_params, page_obj.next_page_number())
            if page_obj.has_next()
            else ""
        ),
        "last_url": page_url(query_params, page_obj.paginator.num_pages),
    }


def sortable_fields():
    return {
        spec["sort"]
        for spec in MOUSE_TABLE_COLUMN_SPECS
        if spec.get("sort")
    }


def mice_page_sortable_fields():
    return {
        spec["sort"]
        for spec in MICE_PAGE_TABLE_COLUMN_SPECS
        if spec.get("sort")
    }


def project_page_sortable_fields():
    return {
        spec["sort"]
        for spec in PROJECT_TABLE_COLUMN_SPECS
        if spec.get("sort")
    }


def experiment_page_sortable_fields():
    return {
        spec["sort"]
        for spec in EXPERIMENT_TABLE_COLUMN_SPECS
        if spec.get("sort")
    }


def build_sortable_columns(
    column_specs,
    current_sort,
    current_direction,
    query_params,
):
    columns = []

    for spec in column_specs:
        sort_key = spec.get("sort")
        column = {
            "label": spec["label"],
            "class": spec.get("header_class", spec.get("cell_class", "")),
        }

        if sort_key:
            next_direction = (
                "desc"
                if current_sort == sort_key and current_direction == "asc"
                else "asc"
            )
            column["sort_url"] = query_url(
                query_params,
                page=None,
                sort=sort_key,
                direction=next_direction,
            )

            if current_sort == sort_key:
                column["sort_state"] = current_direction

        columns.append(column)

    return columns


def build_cell(obj, spec, *, genotype_labels=None):
    if spec.get("format") == "crossing_type_summary":
        value = format_crossing_type_summary(obj)
    elif spec.get("format") == "recording_mice":
        value = format_recording_mice_links(obj, genotype_labels=genotype_labels)
    elif spec.get("format") == "recording_crossing":
        value = format_recording_crossing(obj)
    elif spec.get("format") == "recording_genotype":
        value = format_recording_genotype(obj, genotype_labels=genotype_labels)
    elif spec.get("format") == "severity_status":
        value = format_severity_status(obj)
    else:
        value = format_value(resolve_attr(obj, spec["key"]), spec.get("format"))
    cell = {
        "value": value,
        "class": spec.get("cell_class", ""),
    }

    url_factory = spec.get("url")
    if url_factory:
        cell["url"] = url_factory(obj)
        cell["link_class"] = spec.get("link_class", "")
        if spec.get("title"):
            cell["title"] = spec["title"]

    return cell


def format_recording_mice_links(recording, *, genotype_labels=None):
    mice = sorted(
        recording.mice(manager="all_objects").all(),
        key=lambda mouse: mouse.mouse_id.lower(),
    )

    if not mice:
        return EMPTY_VALUE

    show_age = recording.recording_type.show_animal_age
    # A single animal's genetics already appear in the dedicated Crossing
    # and Genotype columns, so it is only repeated per-animal when the
    # recording groups several animals together.
    show_genetics = len(mice) > 1
    if show_genetics and genotype_labels is None:
        genotype_labels = genotype_category_labels()
    animal_links = format_html_join(
        "",
        '<div class="recording-animal">{}{}</div>',
        (
            (
                format_animal_id_link(mouse, recording),
                format_animal_genetics_line(mouse, genotype_labels)
                if show_genetics else "",
            )
            for mouse in mice
        ),
    )
    animal_links = format_html(
        '<div class="recording-animal-links">{}</div>',
        animal_links,
    )

    if len(mice) > 1:
        age_summary = (
            recording_animal_age_summary(mice, recording.recording_date)
            if show_age else ""
        )
        return format_html(
            '<details class="recording-animals"><summary>{} animals{}</summary>{}</details>',
            len(mice), age_summary,
            animal_links,
        )

    return animal_links


def format_animal_expand_toggle(recording, count):
    show_age = recording.recording_type.show_animal_age
    age_summary = (
        recording_animal_age_summary(recording.mice(manager="all_objects").all(), recording.recording_date)
        if show_age
        else ""
    )
    return format_html(
        '<button type="button" class="animal-expand-toggle" '
        'data-animal-toggle="recording-{}" aria-expanded="false">{} animals{}</button>',
        recording.pk,
        count,
        age_summary,
    )


def format_animal_id_link(mouse, recording):
    show_age = recording.recording_type.show_animal_age
    age_badge = (
        recording_animal_age_badge(mouse, recording.recording_date) if show_age else ""
    )
    if mouse.archived_at:
        return format_html(
            '<a class="mouse-link deleted-animal" href="{}"><s>{}</s> <span class="status-label">Deleted</span>{}</a>',
            reverse("lab:animal_summary", args=[mouse.pk]), mouse.mouse_id, age_badge,
        )
    return format_html(
        '<a class="mouse-link" href="{}"><span>{}</span>{}</a>',
        reverse("lab:animal_summary", args=[mouse.pk]), mouse.mouse_id, age_badge,
    )


def recording_animal_children(
    recording,
    leading_specs,
    genetics_specs,
    display_fields,
    trailing_specs,
    *,
    genotype_labels=None,
    include_select_cell=True,
):
    children = []
    if genotype_labels is None and any(
        spec.get("format") == "recording_genotype" for spec in genetics_specs
    ):
        genotype_labels = genotype_category_labels()
    mice = sorted(
        recording.mice(manager="all_objects").all(),
        key=lambda mouse: (mouse.mouse_id.lower(), mouse.mouse_id),
    )
    for mouse in mice:
        cells = [{"class": "select-cell", "value": ""}] if include_select_cell else []
        for spec in leading_specs:
            cls = spec.get("cell_class", "")
            if spec.get("format") == "recording_mice":
                cells.append({"class": cls, "value": format_animal_id_link(mouse, recording)})
            else:
                cells.append({"class": cls, "value": ""})
        for spec in genetics_specs:
            cls = spec.get("cell_class", "")
            if spec.get("format") == "recording_crossing":
                cells.append({"class": cls, "value": mouse.genetics_crossing_display or ""})
            elif spec.get("format") == "recording_genotype":
                cells.append({
                    "class": cls,
                    "value": mouse.genetics_genotype_zygosity_display_with_labels(
                        genotype_labels
                    ) or "",
                })
            else:
                cells.append({"class": cls, "value": ""})
        for _ in display_fields:
            cells.append({"class": "recording-field-cell", "value": ""})
        for spec in trailing_specs:
            cells.append({"class": spec.get("cell_class", ""), "value": ""})
        cells.append({"class": "action-cell", "value": ""})
        children.append({"class": "recording-animal-child", "cells": cells})
    return children


def format_animal_genetics_line(mouse, labels=None):
    if labels is None:
        labels = genotype_category_labels()
    bits = [
        (mouse.genetics_crossing_display or "").strip(),
        (mouse.genetics_genotype_zygosity_display_with_labels(labels) or "").strip(),
    ]
    bits = [bit for bit in bits if bit]

    if not bits:
        return ""

    # Crossing on its own line, zygosity on the following line.
    return format_html(
        '<div class="recording-animal-genetics">{}</div>',
        format_html_join("", "<div>{}</div>", ((bit,) for bit in bits)),
    )


def recording_mouse_genetics_labels(recording, attribute, *, genotype_labels=None):
    labels = []

    for mouse in sorted(recording.mice(manager="all_objects").all(), key=lambda mouse: mouse.mouse_id.lower()):
        if attribute in ("genetics_genotype_display", "genetics_genotype_zygosity"):
            if genotype_labels is None:
                genotype_labels = genotype_category_labels()
            if attribute == "genetics_genotype_zygosity":
                value = mouse.genetics_genotype_zygosity_display_with_labels(genotype_labels)
            else:
                value = mouse.genetics_genotype_display_with_labels(genotype_labels)
        else:
            value = getattr(mouse, attribute)

        label = (value or "").strip()

        if label and label not in labels:
            labels.append(label)

    return labels


def format_recording_crossing(recording):
    labels = recording_mouse_genetics_labels(recording, "genetics_crossing_display")

    if not labels:
        return EMPTY_VALUE
    if len(labels) == 1:
        return format_html("{}", labels[0])
    return format_html("{}", f"{len(labels)} crossings")


def format_recording_genotype(recording, *, genotype_labels=None):
    labels = recording_mouse_genetics_labels(
        recording,
        "genetics_genotype_zygosity",
        genotype_labels=genotype_labels,
    )

    if not labels:
        return EMPTY_VALUE
    if len(labels) == 1:
        return format_html("{}", labels[0])
    return format_html("{}", "varies")


def recording_animal_age_badge(mouse, recording_date):
    age_days = mouse.age_on(recording_date)
    display = format_postnatal_age(age_days)
    if display is None:
        return format_html(
            '<span class="animal-age animal-age-unknown">Age unknown</span>'
        )
    return format_html(
        '<span class="animal-age" title="Postnatal day {}" aria-label="Postnatal day {}">{}</span>',
        age_days, age_days, display,
    )


def recording_animal_age_summary(mice, recording_date):
    known = sorted(
        age for age in (mouse.age_on(recording_date) for mouse in mice)
        if age is not None
    )
    unknown_count = len(mice) - len(known)
    if not known:
        label = "Age unknown"
    elif known[0] == known[-1]:
        label = format_postnatal_age(known[0])
    else:
        label = f"{format_postnatal_age(known[0])}–{format_postnatal_age(known[-1])}"
    if unknown_count and known:
        label = f"{label} · {unknown_count} unknown"
    return format_html(
        ' <span class="animal-age animal-age-summary">{}</span>', label,
    )


def format_crossing_type_summary(mouse):
    crossing = mouse.genetics_crossing_display or "n/a"
    crossing_type = mouse.genetics_crossing_type_display or "n/a"

    return format_html("{}<br>{}", crossing, crossing_type)


def resolve_attr(obj, path):
    value = obj

    for part in path.split("__"):
        if value is None:
            return None

        value = getattr(value, part)

        if callable(value):
            value = value()

    return value


def format_value(value, value_format=None):
    if value is None or value == "" or value == []:
        return EMPTY_VALUE

    if value_format == "date":
        return value.strftime("%d/%m/%Y")

    if value_format == "linebreaks":
        return linebreaksbr(value)

    if value_format == "recording_paths":
        return format_html_join(
            format_html("<br>"),
            "{}",
            ((path,) for path in value),
        )

    if value_format == "yesno":
        return "Yes" if value else "No"

    if value_format == "user_tag":
        return user_tag_html(value)

    if value_format == "procedure_user_tag":
        return procedure_user_tag_html(value)

    if value_format == "user_tags":
        users = value.all() if hasattr(value, "all") else value
        tags = user_tags_html(users)
        return tags or EMPTY_VALUE

    return value


def format_procedure_status(procedures):
    """Who performed the latest procedure of a type, plus how many there are.
    "Done" stands in when no performer was recorded."""
    procedures = list(procedures or [])

    if not procedures:
        return format_html('<span class="empty-mark">&mdash;</span>')

    procedure = latest_procedure(procedures)
    if procedure.performed_by_id or procedure.lab_member:
        performer = procedure_user_tag_html(procedure.performed_by, procedure.lab_member)
    else:
        performer = "Done"
    parts = [format_html('<div class="procedure-detail">{}</div>', performer)]

    if len(procedures) > 1:
        parts.append(
            format_html(
                '<div class="procedure-detail">{} procedures</div>',
                len(procedures),
            )
        )

    return format_html_join("", "{}", ((part,) for part in parts))


def format_severity_status(mouse):
    """Severity experienced, flagged once per animal when it exceeds the
    protocol's maximum severity."""
    severity = mouse.get_severity_display() or EMPTY_VALUE
    if not mouse.severity_exceeded:
        return severity
    return format_html(
        '{}<span class="severity-exceeded-badge">Exceeds protocol max ({})</span>',
        severity,
        mouse.protocol.get_max_severity_display(),
    )


def latest_procedure(procedures):
    return max(
        procedures,
        key=lambda procedure: (
            procedure.date or date.min,
            procedure.pk or 0,
        ),
    )


def page_url(query_params, page_number):
    return query_url(query_params, page=page_number)


def query_url(query_params, **updates):
    params = query_params.copy()

    for key, value in updates.items():
        params.pop(key, None)
        if value is not None and value != "":
            params[key] = value

    encoded = params.urlencode()
    if not encoded:
        return "?"

    return f"?{encoded}"

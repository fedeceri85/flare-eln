"""Litter creation and pending procedure validation."""

from copy import deepcopy

from django import forms
from django.db.models import F

from ..utils import litter_id_prefix, parse_mouse_numbers
from ..models import (
    ANIMAL_ID_MIN_LENGTH,
    ANIMAL_ID_MIN_LENGTH_MESSAGE,
    Crossing,
    Mouse,
    Protocol,
    MAX_SEVERITY_CHOICES,
    genotype_category_choices,
)
from .genetics import (
    MouseStructuredGeneticsMixin,
    genotype_field_name,
    visible_field_sections_for_names,
    configure_genotype_modes,
    uses_shared_genotype,
)
from .common import html_date_input, limit_protocols_to_user
from .parentage import configure_parent_controls, clean_parent_controls
from .procedures import BulkProcedureCreateForm as BulkProcedureCreateForm  # re-exported for compatibility
from .procedures import validate_procedure_drafts


ANIMAL_FORM_DRAFT_SESSION_KEY = "animal_form_drafts"
ANIMAL_FORM_DRAFT_MAX_AGE = 60 * 60
ANIMAL_FORM_DRAFT_LIMIT = 5


class LitterCreateForm(MouseStructuredGeneticsMixin, forms.Form):
    ID_FIELDS = ["no_id_available", "mouse_id_prefix", "mouse_numbers"]
    MOUSE_FIELDS = [
        "date_of_birth",
        "breeding_pair",
        "colour",
        "crossing_search",
        "status",
        "protocol",
        "protocol_start_date",
        "cull_date",
        "severity",
        "notes",
    ]
    dynamic_mouse_count = True

    marking_type = forms.ChoiceField(
        required=False, choices=Mouse.MARKING_CHOICES, initial="other", label="Local ID type",
        help_text="Applies to every animal in this litter. Other is the default; local identifiers can be left blank.",
    )
    no_id_available = forms.BooleanField(
        required=False, label="No ID available — generate IDs",
        help_text="Fill the prefix from date of birth, breeding pair and crossing. Uncheck to use your own prefix or leave it blank.",
    )
    mouse_id_prefix = forms.CharField(
        required=False, max_length=100, label="Prefix",
        help_text="Optional. Animal IDs are this prefix followed by each number. For one arbitrary ID, enter the full ID here and leave Numbers blank.",
    )
    mouse_numbers = forms.CharField(
        required=False, max_length=5000, label="Numbers",
        help_text="Enter numbers, ranges or both: 1,3,5-7 creates five animals. Leading zeros are preserved.",
        widget=forms.TextInput(attrs={"placeholder": "1,3,5-7"}),
    )
    breeding_pair = forms.CharField(
        required=False, max_length=100, label="Breeding pair",
        help_text="Required when No ID available is checked.",
    )

    colour = forms.CharField(required=False, max_length=100, label="Colour")

    date_of_birth = forms.DateField(
        required=False,
        widget=html_date_input(),
        label="Date of birth",
        help_text="Required when No ID available is checked.",
    )
    crossing_definition = forms.ModelChoiceField(
        required=False,
        queryset=Crossing.objects.none(),
        label="Crossing",
    )
    status = forms.ChoiceField(
        choices=Mouse.STATUS_CHOICES,
        initial="Alive",
        label="Status",
    )
    protocol = forms.ModelChoiceField(
        required=True,
        queryset=Protocol.objects.select_related("licence").order_by(
            F("licence__reference").asc(nulls_first=True),
            "protocol_number",
        ),
        label="Protocol",
    )
    protocol_start_date = forms.DateField(
        required=False,
        widget=html_date_input(),
        label="Protocol start date",
    )
    cull_date = forms.DateField(
        required=False,
        widget=html_date_input(),
        label="Cull date",
    )
    severity = forms.ChoiceField(
        required=False,
        choices=[("", "---------"), *MAX_SEVERITY_CHOICES],
        label="Max severity experienced",
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 4}),
        label="Notes",
    )

    procedure_drafts = forms.JSONField(required=False, initial=list, widget=forms.HiddenInput)

    def clean_procedure_drafts(self):
        return validate_procedure_drafts(self.cleaned_data.get("procedure_drafts"))

    def clean_mouse_id_prefix(self):
        return (self.cleaned_data.get("mouse_id_prefix") or "").strip()

    def __init__(self, *args, **kwargs):
        selected_protocol = kwargs.pop("selected_protocol", None)
        user = kwargs.pop("user", None)
        self.instance = Mouse()
        super().__init__(*args, **kwargs)

        self.fields["protocol"].required = True
        self.fields["protocol"].empty_label = "Select a protocol"
        self.fields["protocol"].queryset = Protocol.objects.select_related("licence").order_by(
            F("licence__reference").asc(nulls_first=True),
            "protocol_number",
        )
        limit_protocols_to_user(self.fields["protocol"], user)

        if selected_protocol is not None:
            self.fields["protocol"].initial = selected_protocol
            self.fields["protocol"].empty_label = None
            self.fields["protocol"].disabled = True

        self.configure_genetics_fields()
        self.crossing_lines = self.selected_crossing.ordered_lines() if self.selected_crossing else []
        if self.is_bound:
            self.data = self.data.copy()
            # Older callers may omit status; use the same default as a new Mouse.
            self.data.setdefault(self.add_prefix("status"), Mouse._meta.get_field("status").get_default())
            self.data[self.add_prefix("mouse_id_prefix")] = self.data.get(self.add_prefix("mouse_id_prefix"), "").strip()
        self.numbers_error = None
        self.numbers = []
        if self.is_bound:
            try:
                raw_numbers = self.data.get(self.add_prefix("mouse_numbers"), "")
                if not raw_numbers.strip() and self.data.get(self.add_prefix("mouse_id_prefix")) and not self.data.get(self.add_prefix("no_id_available")):
                    self.numbers = [""]
                else:
                    self.numbers = parse_mouse_numbers(raw_numbers)
            except ValueError as exc:
                self.numbers_error = str(exc)
        if self.is_bound and self.data.get(self.add_prefix("no_id_available")):
            try:
                dob = self.fields["date_of_birth"].clean(self.data.get(self.add_prefix("date_of_birth")))
                pair = self.data.get(self.add_prefix("breeding_pair"), "").strip()
                prefix = litter_id_prefix(dob, pair, self.selected_crossing) if dob and pair and self.selected_crossing else ""
            except forms.ValidationError:
                prefix = ""
            self.data = self.data.copy()
            self.data[self.add_prefix("mouse_id_prefix")] = prefix
            self.fields["mouse_id_prefix"].widget.attrs["readonly"] = True
        automatic_ids = bool(
            self.data.get(self.add_prefix("no_id_available"))
        )
        self.id_numbers = {
            number: number.zfill(2) if automatic_ids else number
            for number in self.numbers
        }
        self.single_mouse_mode = len(self.numbers) <= 1
        configure_genotype_modes(self, individual_default=True)
        self.configure_individual_detail_overrides()
        self.mouse_rows = []
        choices = genotype_category_choices()
        for number in self.numbers:
            stem = f"pup_{number}"
            for suffix, field in {
                "marking": forms.CharField(required=False, max_length=100, label="Local identifier"),
                "sex": forms.ChoiceField(required=False, choices=[("", "Unknown"), *Mouse.SEX_CHOICES], label="Sex"),
            }.items():
                field.widget.attrs["aria-label"] = f"Animal {number}: {field.label}"
                self.fields[f"{stem}_{suffix}"] = field
            row_crossing = self.individual_crossing(number) or self.selected_crossing
            row_lines = row_crossing.ordered_lines() if row_crossing else []
            genotype_fields = []
            for line in row_lines:
                name = f"{stem}_{genotype_field_name(line)}"
                shared_name = genotype_field_name(line)
                legacy_apply = "apply_shared_genotype" in self.data and not self.data.get(self.add_prefix("genotype_modes_present"))
                if (self.is_bound
                        and (self.add_prefix(name) not in self.data or legacy_apply
                             or (not self.single_mouse_mode and shared_name in self.genotype_fields and uses_shared_genotype(self, line)))):
                    # Seed new rows, preserving every explicitly posted individual result.
                    self.data[self.add_prefix(name)] = self.data.get(self.add_prefix(shared_name), "unknown")
                    uncertainty_name = self.add_prefix(f"{name}_uncertain")
                    if (uncertainty_name not in self.data or legacy_apply
                            or (not self.single_mouse_mode and shared_name in self.genotype_fields and uses_shared_genotype(self, line))):
                        self.data[uncertainty_name] = self.data.get(
                            self.add_prefix(f"{shared_name}_uncertain"), "")
                self.fields[name] = forms.ChoiceField(required=False, choices=choices, initial="unknown", label=line.name,
                    widget=forms.Select(attrs={"data-individual-genotype-field": "true", "data-line-id": line.pk}))
                self.fields[name].widget.attrs["aria-label"] = f"Animal {number}: {line.name} genotype"
                self.fields[f"{name}_uncertain"] = forms.BooleanField(
                    required=False, label="Uncertain", widget=forms.CheckboxInput(attrs={
                        "aria-label": f"Animal {number}: {line.name} uncertain result",
                        "data-individual-genotype-uncertainty": "true", "data-line-id": line.pk,
                    }),
                )
                self[name].uncertainty_field = self[f"{name}_uncertain"]
                genotype_fields.append(self[name])
            self.mouse_rows.append({
                "number": number,
                "mouse_id": f'{self.data.get(self.add_prefix("mouse_id_prefix"), "")}{self.id_numbers[number]}',
                "local_identifier": self[f"{stem}_marking"],
                "sex": self[f"{stem}_sex"], "genotype_fields": genotype_fields,
                "crossing": row_crossing.display_name if row_crossing else "",
            })

        new_animals = [(number, Mouse(mouse_id=row["mouse_id"])) for number, row in zip(self.numbers, self.mouse_rows)]
        configure_parent_controls(self, new_animals=new_animals)

    def configure_individual_detail_overrides(self):
        self.individual_detail_rows = []
        self.individual_detail_fields = {}
        names = ["date_of_birth", "breeding_pair", "colour", "status", "severity", "cull_date",
                 "protocol", "protocol_start_date", "crossing_definition", "notes"]
        for number in self.numbers:
            items = []
            for name in names:
                field_name = f"pup_{number}_override_{name}"
                toggle = f"{field_name}_enabled"
                self.fields[toggle] = forms.BooleanField(required=False, label=f"Override {name}")
                field = deepcopy(self.fields[name])
                enabled = self.is_bound and forms.BooleanField(required=False).clean(self.data.get(self.add_prefix(toggle)))
                field.disabled = self.is_bound and not enabled
                field.required = enabled and name in {"status", "protocol", "crossing_definition"}
                if name == "crossing_definition":
                    field.widget = forms.Select(attrs={"data-litter-crossing-override": ""})
                    self.fields[toggle].widget.attrs["data-litter-crossing-override"] = ""
                if name == "notes":
                    field.widget.attrs["rows"] = 2
                    field.help_text = "Replaces shared notes for this animal. Leave blank to clear."
                field.widget.attrs["aria-label"] = f"Animal {number}: {field.label} override"
                self.fields[field_name] = field
                items.append({"checkbox": self[toggle], "field": self[field_name], "target": name})
            self.individual_detail_fields[number] = items
            self.individual_detail_rows.append({
                "mouse_id": f'{self.data.get(self.add_prefix("mouse_id_prefix"), "")}{self.id_numbers[number]}', "fields": items})

    @property
    def individual_detail_errors(self):
        for row in self.individual_detail_rows:
            row["has_errors"] = any(item["field"].errors or item["checkbox"].errors for item in row["fields"])
        return any(row["has_errors"] for row in self.individual_detail_rows)

    @property
    def show_detail_overrides(self):
        return not self.single_mouse_mode or any(
            item["checkbox"].value() for row in self.individual_detail_rows for item in row["fields"]
        )

    @property
    def show_parent_overrides(self):
        return not self.single_mouse_mode or any(
            control["checkbox"].value() for row in self.creation_parent_rows for control in row["controls"]
        )

    def individual_crossing(self, number):
        name = f"pup_{number}_override_crossing_definition"
        if self.is_bound and self.data.get(self.add_prefix(f"{name}_enabled")):
            try:
                return self.fields[name].clean(self.data.get(self.add_prefix(name)))
            except forms.ValidationError:
                pass
        return None

    def individual_values(self, number):
        values = {name: self.cleaned_data.get(name) for name in
                  ("date_of_birth", "breeding_pair", "colour", "status", "severity", "cull_date", "protocol",
                   "protocol_start_date", "crossing_definition", "notes")}
        for item in self.individual_detail_fields.get(number, []):
            if self.cleaned_data.get(item["checkbox"].name):
                values[item["target"]] = self.cleaned_data.get(item["field"].name)
        return values

    def clean(self):
        cleaned_data = super().clean()
        if self.numbers_error:
            self.add_error("mouse_numbers", self.numbers_error)
        if cleaned_data.get("no_id_available"):
            for field_name in ("date_of_birth", "breeding_pair"):
                if not cleaned_data.get(field_name):
                    self.add_error(field_name, "Required when No ID available is checked.")
        prefix = cleaned_data.get("mouse_id_prefix", "")
        mouse_ids = [f"{prefix}{self.id_numbers[number]}" for number in self.numbers]
        if len(mouse_ids) != len(set(mouse_ids)):
            self.add_error(
                "mouse_numbers",
                "Animal numbers produce duplicate automatic IDs.",
            )
        if any(len(mouse_id) > 100 for mouse_id in mouse_ids):
            self.add_error("mouse_id_prefix", "Animal IDs must be 100 characters or fewer.")
        if any(len(mouse_id) < ANIMAL_ID_MIN_LENGTH for mouse_id in mouse_ids):
            self.add_error("mouse_id_prefix", ANIMAL_ID_MIN_LENGTH_MESSAGE)
        existing_ids = list(Mouse.all_objects.filter(pk__in=mouse_ids).values_list("pk", flat=True)[:5])
        if existing_ids:
            self.add_error("mouse_numbers", f"Animal IDs already exist: {', '.join(existing_ids)}.")
        markings = set()
        for number in self.numbers:
            name = f"pup_{number}_marking"
            marking = cleaned_data.get(name, "")
            if marking and cleaned_data.get("no_id_available"):
                if marking in markings:
                    self.add_error(name, "This local identifier is already used by another animal in this litter.")
                markings.add(marking)

        protocol = cleaned_data.get("protocol")
        if (protocol is not None and not protocol.allows_regulated_procedures
                and cleaned_data.get("procedure_drafts")):
            self.add_error("procedure_drafts", "This protocol does not allow regulated procedures.")

        clean_parent_controls(self)
        for number in self.numbers:
            values = self.individual_values(number)
            protocol = values.get("protocol")
            if protocol is not None and not protocol.allows_regulated_procedures and cleaned_data.get("procedure_drafts"):
                name = f"pup_{number}_override_protocol"
                self.add_error(name, "This animal’s protocol does not allow the listed procedures.")
        return cleaned_data

    @property
    def id_bound_fields(self):
        return [
            self[field_name]
            for field_name in self.ID_FIELDS
        ]

    @property
    def mouse_bound_field_sections(self):
        field_names = []

        for field_name in self.MOUSE_FIELDS:
            field_names.append(field_name)

            if field_name == "crossing_search":
                field_names.extend(self.genotype_fields)

        return visible_field_sections_for_names(
            self,
            field_names,
            self.genotype_fields,
        )

    @property
    def shared_mouse_field_groups(self):
        return [
            {"title": title, "fields": [self[name] for name in names]}
            for title, names in (
                ("Origin", ("date_of_birth", "breeding_pair", "colour")),
                ("Animal status", ("status", "severity", "cull_date")),
                ("Protocol", ("protocol", "protocol_start_date")),
            )
        ]

    def mouse_creation_rows(self):
        prefix = self.cleaned_data.get("mouse_id_prefix", "")
        for number in self.numbers:
            stem = f"pup_{number}"
            values = self.individual_values(number)
            crossing = values["crossing_definition"]
            lines = crossing.ordered_lines() if crossing else []
            yield {
                "details": values,
                "mouse_id": f"{prefix}{self.id_numbers[number]}",
                "tattoo": self.cleaned_data.get(f"{stem}_marking", ""),
                "marking_type": self.cleaned_data.get("marking_type", ""),
                "sex": self.cleaned_data.get(f"{stem}_sex", ""),
                "genotype_values": {
                    line.pk: self.cleaned_data.get(f"{stem}_{genotype_field_name(line)}") or "unknown"
                    for line in lines
                },
                "uncertainty_values": {
                    line.pk: self.cleaned_data.get(f"{stem}_{genotype_field_name(line)}_uncertain", False)
                    for line in lines
                },
            }

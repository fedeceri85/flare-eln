"""Individual and bulk procedure creation and editing forms."""

from django import forms

from ..access import eligible_collaborators
from ..models import Procedure, ProcedureType
from ..user_display import UserChoiceField, use_user_picker
from .common import HTML_DATE_FORMAT


class BaseProcedureForm(forms.ModelForm):
    class Meta:
        model = Procedure
        fields = [
            "procedure_type",
            "date",
            "performed_by",
            "lab_member",
            "notes",
        ]
        labels = {
            "procedure_type": "Procedure type",
            "date": "Date",
        }
        widgets = {
            "date": forms.DateInput(
                format=HTML_DATE_FORMAT,
                attrs={"type": "date"},
            ),
            "lab_member": forms.HiddenInput(),
            "notes": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        self.mouse = kwargs.pop("mouse", None)
        actor = kwargs.pop("actor", None)
        super().__init__(*args, **kwargs)

        self.fields["procedure_type"].queryset = (
            ProcedureType.objects.all().order_by("name")
        )
        self.fields["performed_by"].queryset = eligible_collaborators()
        self.fields["performed_by"].__class__ = UserChoiceField
        use_user_picker(self.fields["performed_by"], "Type a name", empty_label="Not recorded")
        if not self.instance.pk and actor is not None:
            self.fields["performed_by"].initial = actor


class ProcedureCreateForm(BaseProcedureForm):
    class Meta(BaseProcedureForm.Meta):
        help_texts = {
            "procedure_type": (
                "This always adds a new procedure row for the animal."
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.can_create_procedure = (
            self.mouse is None
            or self.mouse.protocol.allows_regulated_procedures
        )

        if not self.can_create_procedure:
            for field in self.fields.values():
                field.disabled = True
                field.required = False

            self.fields["procedure_type"].help_text = (
                "Regulated procedure creation is disabled for this protocol."
            )

    def clean(self):
        cleaned_data = super().clean()

        if not self.can_create_procedure:
            raise forms.ValidationError(
                "This protocol does not allow regulated procedures."
            )

        return cleaned_data


class ProcedureEditForm(BaseProcedureForm):
    class Meta(BaseProcedureForm.Meta):
        help_texts = {
            "procedure_type": "Changing this edits only the selected procedure row.",
        }


class ProcedureCancellationForm(forms.Form):
    cancellation_reason = forms.CharField(
        label="Cancellation reason",
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    def clean_cancellation_reason(self):
        reason = self.cleaned_data["cancellation_reason"].strip()
        if not reason:
            raise forms.ValidationError("Explain why this procedure record is being cancelled.")
        return reason


class BulkProcedureCreateForm(BaseProcedureForm):
    def __init__(self, *args, **kwargs):
        kwargs["prefix"] = "new_procedure"
        super().__init__(*args, **kwargs)


def validate_procedure_drafts(drafts):
    """Validate the pending procedure list shared by animal and spreadsheet imports."""
    if drafts is None:
        return []
    if not isinstance(drafts, list) or len(drafts) > 100:
        raise forms.ValidationError("Add up to 100 procedures as a list.")
    validated = []
    for index, draft in enumerate(drafts, 1):
        if (not isinstance(draft, dict)
                or any(not isinstance(draft.get(name, ""), str)
                       for name in ("date", "lab_member", "notes"))
                or not isinstance(draft.get("procedure_type", ""), (str, int))
                or isinstance(draft.get("procedure_type"), bool)):
            raise forms.ValidationError(f"Procedure {index}: invalid procedure details.")
        procedure_form = BulkProcedureCreateForm({
            f"new_procedure-{name}": draft.get(name, "")
            for name in ("procedure_type", "date", "performed_by", "lab_member", "notes")
        })
        if not procedure_form.is_valid():
            errors = "; ".join(
                f"{procedure_form.fields[name].label or name}: {', '.join(messages)}"
                for name, messages in procedure_form.errors.items()
            )
            raise forms.ValidationError(f"Procedure {index}: {errors}")
        validated.append(procedure_form.cleaned_data)
    return validated


class ExistingProcedureBulkForm(forms.Form):
    selected_procedures = forms.ModelMultipleChoiceField(
        queryset=Procedure.objects.none(), widget=forms.MultipleHiddenInput,
        error_messages={"invalid_choice": "One or more procedures are no longer available in this animal selection."},
    )
    snapshot = forms.CharField(required=False, widget=forms.HiddenInput)
    update_procedure_type = forms.BooleanField(required=False, label="Update procedure type")
    procedure_type = forms.ModelChoiceField(queryset=ProcedureType.objects.all(), required=False)
    update_date = forms.BooleanField(required=False, label="Update date")
    date = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}, format=HTML_DATE_FORMAT))
    update_performed_by = forms.BooleanField(required=False, label="Update performer")
    performed_by = forms.ModelChoiceField(queryset=eligible_collaborators(), required=False)
    # Accepted for old drafts and imports, but no longer shown in the editor.
    update_lab_member = forms.BooleanField(required=False, widget=forms.HiddenInput)
    lab_member = forms.CharField(required=False, max_length=100, widget=forms.HiddenInput)
    update_notes = forms.BooleanField(required=False, label="Update notes")
    notes = forms.CharField(required=False, label="Notes", widget=forms.Textarea(attrs={"rows": 2}))
    cancellation_reason = forms.CharField(
        required=False,
        label="Cancellation reason",
        widget=forms.Textarea(attrs={"rows": 2}),
    )
    editable_fields = ("procedure_type", "date", "performed_by", "notes")

    def __init__(self, *args, procedures, cancelling=False, **kwargs):
        self.cancelling = cancelling
        kwargs["prefix"] = "existing_procedures"
        super().__init__(*args, **kwargs)
        self.fields["performed_by"].__class__ = UserChoiceField
        use_user_picker(self.fields["performed_by"], "Type a name", empty_label="Not recorded")
        self.fields["selected_procedures"].queryset = procedures
        for name in self.editable_fields:
            self.fields[name].disabled = cancelling or not (self.is_bound and self.data.get(self.add_prefix(f"update_{name}")))
        self.fields["cancellation_reason"].required = cancelling

    @property
    def update_fields(self):
        return [{"checkbox": self[f"update_{name}"], "field": self[name]} for name in self.editable_fields]

    def clean(self):
        data = super().clean()
        if self.cancelling:
            reason = (data.get("cancellation_reason") or "").strip()
            if not reason:
                self.add_error("cancellation_reason", "Explain why these procedure records are being cancelled.")
            data["cancellation_reason"] = reason
            return data
        if not any(data.get(f"update_{name}") for name in (*self.editable_fields, "lab_member")):
            raise forms.ValidationError("Choose at least one field to update.")
        if data.get("update_procedure_type") and not data.get("procedure_type"):
            self.add_error("procedure_type", "Select a valid procedure type.")
        return data

    def updates(self):
        result = {}
        for name in self.editable_fields:
            if self.cleaned_data.get(f"update_{name}"):
                value = self.cleaned_data[name]
                target = f"{name}_id" if name in {"procedure_type", "performed_by"} else name
                result[target] = value.pk if name in {"procedure_type", "performed_by"} and value else None if name == "performed_by" else value
        if self.cleaned_data.get("update_lab_member"):
            result["lab_member"] = self.cleaned_data.get("lab_member", "")
        return result

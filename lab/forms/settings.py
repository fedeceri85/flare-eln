"""Personal and workspace settings forms."""
from django import forms
from django.contrib.auth import get_user_model
from django.db.models import Q

from ..access import (
    eligible_collaborators,
    eligible_licence_managers,
    is_administrator,
    managed_licences,
)
from ..models import (
    GenotypeCategory,
    Procedure,
    ProcedureType,
    ProjectLicence,
    Protocol,
    RecordingField,
    RecordingType,
    Species,
    UserAppearance,
    WorkspaceSettings,
)
from ..user_display import UserNameChoiceField, UserNameMultipleChoiceField, use_user_picker
from .common import html_date_input


class UserAppearanceForm(forms.ModelForm):
    class Meta:
        model = UserAppearance
        fields = ["colour"]
        widgets = {"colour": forms.TextInput(attrs={"type": "color"})}
        help_texts = {
            "colour": "Used behind your name and initials in attribution tags.",
        }


class GenotypeCategoryForm(forms.ModelForm):
    class Meta:
        model = GenotypeCategory
        fields = ["label", "code", "position", "active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["code"].disabled = True
            self.fields["code"].help_text = "Stored category codes cannot be changed."


class RecordingTypeForm(forms.ModelForm):
    class Meta:
        model = RecordingType
        # The slug is generated from the name when the type is created (see RecordingType.save).
        fields = ["name", "plural_name", "description", "active", "show_animal_age", "hide_data_paths_in_table", "hide_notes_in_table", "hide_crossing_in_table", "hide_genotype_in_table"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        duplicate = RecordingType.objects.filter(name__iexact=name).exclude(pk=self.instance.pk)
        if duplicate.exists():
            raise forms.ValidationError("Another recording type already has this name.")
        return name

    @property
    def visible_field_sections(self):
        return [{"fields": [self[name] for name in ("name", "plural_name", "description", "active", "show_animal_age")]}]

    @property
    def inherited_recording_fields(self):
        return [
            {"label": "Data paths", "key": "data_paths", "visibility": self["hide_data_paths_in_table"]},
            {"label": "Notes", "key": "notes", "visibility": self["hide_notes_in_table"]},
            {"label": "Crossing", "key": "crossing", "visibility": self["hide_crossing_in_table"]},
            {"label": "Genotype", "key": "genotype", "visibility": self["hide_genotype_in_table"]},
        ]


class RecordingFieldForm(forms.ModelForm):
    class Meta:
        model = RecordingField
        fields = ["key", "label", "data_type", "required", "choices", "units", "default_value", "active", "display_in_table", "filterable", "order"]
        widgets = {"choices": forms.Textarea(attrs={"rows": 3}), "default_value": forms.Textarea(attrs={"rows": 2})}
        help_texts = {
            "choices": 'For choice fields, enter a JSON list, for example ["Low", "High"].',
            "default_value": 'Optional JSON value, for example 0, false, or "text". User-or-text defaults should be text.',
            "active": "Uncheck to retire this field while keeping historical values.",
        }

    def __init__(self, *args, recording_type, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.recording_type = recording_type

    def clean_key(self):
        key = self.cleaned_data["key"]
        if RecordingField.objects.filter(recording_type=self.instance.recording_type, key=key).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("This key is already used by another field in this recording type.")
        return key


class VisualisationSettingsForm(forms.Form):
    """Toggle shared workspace visualisation preferences."""

    separate_animals_by_dob = forms.BooleanField(
        required=False,
        label="Visually separated animals in Procedure tables",
        help_text=(
            "Tint each Procedure-table row by the animal's date of birth while "
            "the table is ordered by Date added or DOB."
        ),
    )

    def __init__(self, *args, **kwargs):
        self.instance = kwargs.pop("instance", None)
        super().__init__(*args, **kwargs)
        if self.instance:
            self.initial["separate_animals_by_dob"] = self.instance.separate_animals_by_dob

    def save(self):
        instance = self.instance or WorkspaceSettings.singleton()
        instance.separate_animals_by_dob = bool(self.cleaned_data.get("separate_animals_by_dob"))
        instance.save()
        return instance


class ProjectLicenceForm(forms.ModelForm):
    class Meta:
        model = ProjectLicence
        fields = ["reference", "title", "manager", "expiry_date", "active", "members"]
        widgets = {"expiry_date": html_date_input()}
        labels = {"reference": "Licence reference"}

    def __init__(self, *args, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor
        manager = self.fields["manager"]
        # Keep a current manager selectable even if their role has changed.
        queryset = get_user_model().objects.filter(
            Q(pk__in=eligible_licence_managers().values("pk"))
            | Q(pk=self.instance.manager_id)
        ).order_by("username")
        self.fields["manager"] = UserNameChoiceField(
            queryset=queryset.select_related("appearance"),
            required=False,
            empty_label="No manager",
            label=manager.label,
            help_text=manager.help_text,
        )
        # Only Administrators choose who manages a licence. A Lab Manager's
        # new licence is managed by them.
        if not is_administrator(actor):
            self.fields["manager"].disabled = True
            self.fields["manager"].help_text = (
                "Only administrators can change the licence manager."
                if self.instance.pk else
                "You will manage this licence. Only administrators can choose another manager."
            )
            if not self.instance.pk and actor is not None:
                self.fields["manager"].initial = actor.pk

        members = self.fields["members"]
        current_members = self.instance.members.values("pk") if self.instance.pk else []
        self.fields["members"] = UserNameMultipleChoiceField(
            queryset=get_user_model().objects.filter(
                Q(pk__in=eligible_collaborators().values("pk")) | Q(pk__in=current_members)
            ).order_by("username"),
            required=False,
            label="Members",
            help_text=members.help_text,
        )
        use_user_picker(self.fields["members"], "Type a name to add a member")

    def save(self, commit=True):
        licence = super().save(commit=False)
        if not licence.pk and not is_administrator(self.actor) and self.actor is not None:
            licence.manager = self.actor
        if commit:
            licence.save()
            self.save_m2m()
        return licence


class ProtocolForm(forms.ModelForm):
    class Meta:
        model = Protocol
        fields = ["licence", "protocol_number", "name", "description", "max_severity", "allows_regulated_procedures"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["licence"].empty_label = "Any licence (no regulated procedures)"
        if actor is not None:
            # A protocol can only be placed on a licence the user manages.
            self.fields["licence"].queryset = managed_licences(actor).order_by("reference")
            if not is_administrator(actor):
                self.fields["licence"].help_text = (
                    "Licences you manage. Choose Any licence for a protocol without regulated procedures."
                )

    def clean_allows_regulated_procedures(self):
        allows = self.cleaned_data["allows_regulated_procedures"]
        # Same rule as moving animals: regulated procedures must stay valid.
        if (
            self.instance.pk and self.instance.allows_regulated_procedures and not allows
            and Procedure.all_objects.filter(mouse__protocol=self.instance).exists()
        ):
            raise forms.ValidationError(
                "Animals on this protocol have procedure records. Remove them before turning off regulated procedures."
            )
        return allows


class SpeciesForm(forms.ModelForm):
    class Meta:
        model = Species
        fields = ["name", "active"]


class ProcedureTypeForm(forms.ModelForm):
    class Meta:
        model = ProcedureType
        fields = ["name", "description"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

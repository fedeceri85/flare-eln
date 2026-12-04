"""Personal and workspace settings forms."""
from django import forms

from ..models import (
    GenotypeCategory,
    RecordingField,
    RecordingType,
    UserAppearance,
    WorkspaceSettings,
)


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
        fields = ["name", "plural_name", "slug", "description", "active", "show_animal_age", "hide_data_paths_in_table", "hide_notes_in_table", "hide_crossing_in_table", "hide_genotype_in_table"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    @property
    def visible_field_sections(self):
        return [{"fields": [self[name] for name in ("name", "plural_name", "slug", "description", "active", "show_animal_age")]}]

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

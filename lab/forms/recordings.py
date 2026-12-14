"""Recording forms and dynamic recording-field helpers."""

import re
from datetime import date

from django import forms
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.urls import reverse
from django.utils.html import format_html, format_html_join

from ..access import can_link_mouse, licence_refusal_message, mice_outside_licences
from ..models import (
    Experiment,
    Mouse,
    Project,
    Recording,
    RecordingField,
    RecordingType,
)
from .common import HTML_DATE_FORMAT, html_date_input, normalize_choice_values
from ..user_display import user_display_name, user_initials


def matching_users(text, users):
    """People a "User or text" entry refers to. An exact login name wins;
    otherwise active people whose full name or initials match (any case)."""
    wanted = " ".join(str(text or "").split()).casefold()
    if not wanted:
        return []
    by_username = [user for user in users if user.get_username().casefold() == wanted]
    if by_username:
        return by_username
    return [
        user for user in users
        if user.is_active and wanted in {
            " ".join(user.get_full_name().split()).casefold(),
            user_initials(user).casefold(),
        }
    ]


class UserOrTextWidget(forms.TextInput):
    def __init__(self, users, attrs=None):
        self.users = list(users)
        super().__init__(attrs)

    def format_value(self, value):
        if isinstance(value, dict):
            user_id = value.get("user_id")
            user = next((candidate for candidate in self.users if candidate.pk == user_id), None)
            return user.get_username() if user else value.get("text") or value.get("username") or ""
        return super().format_value(value)

    def render(self, name, value, attrs=None, renderer=None):
        attrs = dict(attrs or {})
        list_id = f"{attrs.get('id', name)}_users"
        attrs["list"] = list_id
        attrs["data-user-or-text"] = ""
        control = super().render(name, value, attrs, renderer)
        # The name and initials let user_or_text.js say, as you type, whether
        # the entry will link to a person or be kept as text.
        options = format_html_join(
            "",
            '<option value="{}" data-name="{}" data-initials="{}" data-active="{}">{}</option>',
            (
                (
                    user.get_username(), user_display_name(user), user_initials(user),
                    "1" if user.is_active else "",
                    f"{user_display_name(user)} · {user_initials(user)}",
                )
                for user in self.users
            ),
        )
        return format_html(
            '{}<datalist id="{}">{}</datalist>'
            '<span class="user-or-text-status" data-user-or-text-status aria-live="polite"></span>',
            control, list_id, options,
        )


class UserOrTextField(forms.CharField):
    def __init__(self, *args, users=None, full_name=False, **kwargs):
        self.users = list(users or [])
        self.full_name = full_name
        kwargs["widget"] = UserOrTextWidget(self.users)
        super().__init__(*args, **kwargs)

    def clean(self, value):
        # The spreadsheet import submits values it already matched to a person.
        if isinstance(value, dict):
            value = value.get("username")
        text = super().clean(value)
        if not text:
            return ""
        matches = matching_users(text, self.users)
        if len(matches) > 1:
            choices = " or ".join(f"{user_display_name(user)} ({user.get_username()})" for user in matches)
            raise forms.ValidationError(
                f"“{text}” could be {choices}. Pick one from the list, or type their login name. "
                f"To keep it as text, type it differently, e.g. “{text} (external)”."
            )
        if len(matches) == 1:
            user = matches[0]
            return {
                "user_id": user.pk,
                "text": user_display_name(user) if self.full_name else user_initials(user),
                "username": user.get_username(),
            }
        return text


def parse_recording_paths(value):
    paths = []

    for line in (value or "").splitlines():
        path = line.strip()

        if len(path) >= 2 and path.startswith('"') and path.endswith('"'):
            path = path[1:-1]

        if len(path) >= 2 and path.startswith('\'') and path.endswith('\''):
            path = path[1:-1]
        if '\'' in path:
            path = path.replace('\'', '')
        if path:
            paths.append(path)

    return paths


def recording_type_choices_for_instance(instance=None):
    queryset = RecordingType.objects.filter(active=True)

    if instance and instance.recording_type_id:
        queryset = RecordingType.objects.filter(
            Q(active=True) | Q(pk=instance.recording_type_id)
        )

    return queryset.order_by("name")


class RecordingDestinationForm(forms.Form):
    recording_type = forms.ModelChoiceField(
        label="Recording type",
        queryset=RecordingType.objects.filter(active=True),
        empty_label="Select a recording type",
    )
    project = forms.ModelChoiceField(
        queryset=Project.objects.none(),
        empty_label="Select a project",
    )
    experiment = forms.ModelChoiceField(
        queryset=Experiment.objects.none(),
        empty_label="Select an experiment",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        projects = list(
            Project.objects.filter(active=True, is_service=False).order_by(
                "name", "pk",
            )
        )
        experiments = list(
            Experiment.objects.select_related("project")
            .filter(
                archived=False, project__active=True, project__is_service=False,
                recording_type__active=True,
            )
            .order_by("project__name", "project_id", "name", "pk")
        )
        self.destination_options = [
            {
                "recording_type": str(experiment.recording_type_id),
                "project": str(experiment.project_id),
                "project_name": experiment.project.name,
                "experiment": str(experiment.pk),
                "experiment_name": experiment.name,
            }
            for experiment in experiments
        ]
        self.project_options = [
            {
                "project": str(project.pk),
                "project_name": project.name,
                "add_experiment_url": reverse(
                    "lab:add_experiment", args=[project.pk],
                ),
            }
            for project in projects
        ]
        recording_type_id = str(self["recording_type"].value() or "")
        project_id = str(self["project"].value() or "")
        compatible = [
            experiment for experiment in experiments
            if str(experiment.recording_type_id) == recording_type_id
        ]
        self.fields["project"].queryset = Project.objects.filter(
            pk__in=[project.pk for project in projects],
        ).order_by("name", "pk")
        self.fields["experiment"].queryset = Experiment.objects.filter(
            pk__in=[
                experiment.pk for experiment in compatible
                if str(experiment.project_id) == project_id
            ],
        ).order_by("name", "pk")
        self.fields["experiment"].label_from_instance = lambda experiment: experiment.name


class RecordingForm(forms.Form):
    VALUE_FIELD_PREFIX = "value_"

    mice = forms.CharField(
        required=False,
        label="Animals",
        widget=forms.HiddenInput(),
    )
    recording_date = forms.DateField(
        widget=forms.DateInput(
            format=HTML_DATE_FORMAT,
            attrs={"type": "date"},
        ),
        label="Date",
    )
    data_paths = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 2}),
        label="Recording paths",
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 4}),
        label="Notes",
    )

    def __init__(self, *args, **kwargs):
        self.experiment = kwargs.pop("experiment")
        self.instance = kwargs.pop("instance", None)
        self.owner = kwargs.pop("owner", None)
        # Who is saving: newly added animals must be on their licences.
        self.user = kwargs.pop("user", None)
        selected_mice = kwargs.pop("selected_mice", None)
        selected_mouse = kwargs.pop("selected_mouse", None)
        self.selected_mice = list(selected_mice or [])

        if selected_mouse is not None and selected_mouse not in self.selected_mice:
            self.selected_mice.append(selected_mouse)

        super().__init__(*args, **kwargs)

        self.recording_type = self.experiment.recording_type
        self.dynamic_fields = []
        initial_recording = self.instance
        self.existing_mouse_ids = set()
        if initial_recording is not None and initial_recording.pk:
            self.existing_mouse_ids = set(
                initial_recording.mice(manager="all_objects").values_list("pk", flat=True)
            )
        self.mouse_queryset = (
            Mouse.all_objects
            .filter(Q(archived_at__isnull=True) | Q(pk__in=self.existing_mouse_ids))
            .select_related("crossing_definition", "protocol__licence")
            .order_by("mouse_id")
        )
        self._pending_mice = []

        initial_mouse_ids = []

        if initial_recording is not None and not self.is_bound:
            mouse_ids = initial_recording.mice(manager="all_objects").order_by(
                "mouse_id"
            ).values_list(
                "mouse_id",
                flat=True,
            )
            initial_mouse_ids.extend(mouse_ids)
            self.fields["recording_date"].initial = (
                initial_recording.recording_date
            )
            self.fields["data_paths"].initial = "\n".join(
                initial_recording.data_paths
            )
            self.fields["notes"].initial = initial_recording.notes

        if self.selected_mice and not self.is_bound:
            selected_mouse_ids = [
                mouse.mouse_id
                for mouse in self.selected_mice
            ]
            initial_mouse_ids = self.merge_mouse_ids(
                initial_mouse_ids,
                selected_mouse_ids,
            )

        if not self.is_bound:
            self.fields["mice"].initial = "\n".join(initial_mouse_ids)

        if self.recording_type is None:
            return

        for recording_field in (
            self.recording_type.fields
            .filter(active=True)
            .order_by("order", "label")
        ):
            field_name = self.dynamic_field_name(recording_field)
            self.dynamic_fields.append((field_name, recording_field))
            self.fields[field_name] = self.form_field_for_recording_field(
                recording_field
            )

            if self.is_bound:
                continue

            if (
                initial_recording is not None
                and recording_field.key in initial_recording.values
            ):
                initial = initial_recording.values[recording_field.key]
            else:
                initial = recording_field.default_value

            if recording_field.data_type == RecordingField.DATE and initial:
                initial = date.fromisoformat(initial)

            self.fields[field_name].initial = initial

    def clean_mice(self):
        mouse_ids = self.split_mouse_ids(self.cleaned_data.get("mice") or "")

        if not mouse_ids:
            return []

        mice = []
        seen_mouse_ids = set()
        missing_mouse_ids = []

        for mouse_id in mouse_ids:
            normalized_mouse_id = mouse_id.lower()

            if normalized_mouse_id in seen_mouse_ids:
                continue

            seen_mouse_ids.add(normalized_mouse_id)
            mouse = self.mouse_queryset.filter(mouse_id__iexact=mouse_id).first()

            if mouse is None:
                missing_mouse_ids.append(mouse_id)
            else:
                mice.append(mouse)

        if missing_mouse_ids:
            raise forms.ValidationError(
                "Select registered animal IDs: "
                f"{', '.join(missing_mouse_ids)}."
            )

        if self.user is not None:
            # Animals already on the recording stay when someone else edits it.
            blocked = mice_outside_licences(
                self.user,
                [mouse for mouse in mice if mouse.pk not in self.existing_mouse_ids],
                check=can_link_mouse,
            )
            if blocked:
                raise forms.ValidationError(licence_refusal_message(blocked, "add"))

        return mice

    def clean_data_paths(self):
        return parse_recording_paths(self.cleaned_data.get("data_paths"))

    @staticmethod
    def split_mouse_ids(mouse_ids):
        return [
            mouse_id.strip()
            for mouse_id in re.split(r"[,;\r\n]+", mouse_ids)
            if mouse_id.strip()
        ]

    def merge_mouse_ids(self, *mouse_id_groups):
        merged_mouse_ids = []
        seen_mouse_ids = set()

        for mouse_ids in mouse_id_groups:
            for mouse_id in mouse_ids:
                normalized_mouse_id = mouse_id.lower()

                if normalized_mouse_id in seen_mouse_ids:
                    continue

                seen_mouse_ids.add(normalized_mouse_id)
                merged_mouse_ids.append(mouse_id)

        return merged_mouse_ids

    def selected_mouse_ids(self):
        if self.is_bound:
            mice_value = self.data.get(self.add_prefix("mice"), "")
        else:
            mice_value = self.fields["mice"].initial or ""

        return self.split_mouse_ids(mice_value)

    def selected_mice_for_display(self):
        mouse_ids = self.selected_mouse_ids()

        if not mouse_ids:
            return []

        mice = Mouse.all_objects.filter(
            Q(archived_at__isnull=True) | Q(pk__in=self.existing_mouse_ids),
            pk__in=mouse_ids,
        )
        mice_by_id = {
            mouse.pk: mouse
            for mouse in mice
        }

        return [
            mice_by_id[mouse_id]
            for mouse_id in mouse_ids
            if mouse_id in mice_by_id
        ]

    def dynamic_field_name(self, recording_field):
        return f"{self.VALUE_FIELD_PREFIX}{recording_field.pk}"

    def form_field_for_recording_field(self, recording_field):
        common_kwargs = {
            "required": recording_field.required,
            "label": recording_field.label,
            "help_text": recording_field.units,
        }

        if recording_field.data_type == RecordingField.INTEGER:
            return forms.IntegerField(**common_kwargs)

        if recording_field.data_type == RecordingField.FLOAT:
            return forms.FloatField(**common_kwargs)

        if recording_field.data_type == RecordingField.DATE:
            return forms.DateField(
                widget=html_date_input(),
                **common_kwargs,
            )

        if recording_field.data_type == RecordingField.BOOLEAN:
            return forms.BooleanField(
                required=False,
                label=recording_field.label,
                help_text=recording_field.units,
            )

        if recording_field.data_type == RecordingField.CHOICE:
            choices = normalize_choice_values(recording_field.choices)

            if not recording_field.required:
                choices = [("", "---------"), *choices]

            return forms.ChoiceField(
                choices=choices,
                **common_kwargs,
            )

        if recording_field.data_type in RecordingField.USER_TYPES:
            users = get_user_model().objects.select_related("appearance").order_by("username")
            full_name = recording_field.data_type == RecordingField.USER_FULLNAME_OR_TEXT
            common_kwargs["help_text"] = (
                "Select a username or enter text. Linked users display as "
                + ("full names." if full_name else "initials.")
            )
            return UserOrTextField(users=users, full_name=full_name, max_length=200, **common_kwargs)

        return forms.CharField(
            **common_kwargs,
        )

    def recording_values(self):
        values = {}

        for field_name, recording_field in self.dynamic_fields:
            value = self.cleaned_data.get(field_name)

            if value is None or value == "":
                continue

            if recording_field.data_type == RecordingField.DATE:
                value = value.isoformat()

            values[recording_field.key] = value

        return values

    def save(self, commit=True):
        if self.instance is None:
            recording = Recording(
                experiment=self.experiment,
                recording_type=self.experiment.recording_type,
                owner=self.owner,
            )
        else:
            recording = self.instance
            recording.experiment = self.experiment
            recording.recording_type = self.experiment.recording_type

        mice = self.cleaned_data.get("mice", [])
        recording.recording_date = self.cleaned_data["recording_date"]
        recording.data_paths = self.cleaned_data["data_paths"]
        recording.notes = self.cleaned_data.get("notes", "")
        recording.values = self.recording_values()
        recording.full_clean()
        self._pending_mice = mice

        if commit:
            recording.save()
            recording.mice.set(mice)

        self.instance = recording
        return recording

    def save_m2m(self):
        if self.instance is None or self.instance.pk is None:
            raise ValueError("Save the recording before saving mice.")

        self.instance.mice.set(self._pending_mice)

"""Shared form formats, widgets and choice normalization."""

from django import forms


HTML_DATE_FORMAT = "%Y-%m-%d"


def html_date_input(attrs=None):
    """A browser date picker. <input type="date"> only accepts ISO dates, so the
    value must be rendered as YYYY-MM-DD; Django's locale format (DD/MM/YYYY)
    would show an empty picker and the saved date would be lost on save."""
    return forms.DateInput(
        format=HTML_DATE_FORMAT,
        attrs={**(attrs or {}), "type": "date"},
    )


DATE_WIDGETS = {
    "date_of_birth": html_date_input(),
    "protocol_start_date": html_date_input(),
    "cull_date": html_date_input(),
}


ENGLISH_DATE_FORMAT = "%d/%m/%Y"


HOME_OFFICE_DATE_INPUT_FORMATS = [
    ENGLISH_DATE_FORMAT,
    "%Y-%m-%d",
]


LOCAL_IDENTIFIER_LABEL = "Local identifier"


LOCAL_IDENTIFIER_HELP_TEXT = (
    "Optional tattoo, ear clip or other local identifier. Leave blank for unmarked animals."
)


def normalize_choice_values(choices):
    normalized_choices = []

    for choice in choices or []:
        if isinstance(choice, dict):
            value = choice.get("value", "")
            label = choice.get("label", value)
        elif isinstance(choice, (list, tuple)) and len(choice) >= 2:
            value, label = choice[0], choice[1]
        else:
            value = choice
            label = choice

        normalized_choices.append((value, label))

    return normalized_choices


def limit_protocols_to_user(field, user):
    """Offer only protocols ``user`` may add or move animals onto. The
    queryset also validates submitted values. ``user=None`` keeps all."""
    if user is None:
        return
    from django.db.models import F

    from ..access import workable_protocols

    field.queryset = workable_protocols(user).select_related("licence").order_by(
        F("licence__reference").asc(nulls_first=True), "protocol_number", "protocol_id",
    )

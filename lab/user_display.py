"""Consistent human-readable labels and colours for user attribution."""

import secrets
import re

from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ObjectDoesNotExist
from django.db.models import Q
from django.utils.html import format_html, format_html_join


USER_COLOUR_PALETTE = [
    "#dbeafe",
    "#ccfbf1",
    "#dcfce7",
    "#ecfccb",
    "#fef3c7",
    "#ffedd5",
    "#fee2e2",
    "#fce7f3",
    "#f3e8ff",
    "#e0e7ff",
]
HEX_COLOUR = re.compile(r"^#[0-9a-fA-F]{6}$")


def random_user_colour():
    return secrets.choice(USER_COLOUR_PALETTE)


def user_display_name(user):
    """Return a person's entered name, falling back to their login name."""
    if not user:
        return ""
    return user.get_full_name().strip() or user.get_username()


def user_search_q(text, *paths):
    """Q matching records where one user on any of ``paths`` matches ``text``.

    Every word must match that user's login name, first name or last name, so
    "Ada Lovelace" matches first and last name together. Combine the result in
    a single ``filter()`` call so all words are checked on the same user.
    """
    words = text.split()
    query = Q()
    for path in paths:
        person = Q()
        for word in words:
            person &= (
                Q(**{f"{path}__username__icontains": word})
                | Q(**{f"{path}__first_name__icontains": word})
                | Q(**{f"{path}__last_name__icontains": word})
            )
        query |= person
    return query


def user_initials(user):
    """Use entered initials for compact scientific attribution."""
    if not user:
        return ""
    initials = "".join(
        value.strip()[0]
        for value in (user.first_name, user.last_name)
        if value and value.strip()
    ).upper()
    return initials or user.get_username()


def user_colour(user):
    """Return the stored colour, with a safe fallback for legacy rows."""
    if not user:
        return "#eef2f5"
    try:
        colour = user.appearance.colour
    except (AttributeError, ObjectDoesNotExist):
        colour = ""
    if HEX_COLOUR.fullmatch(colour or ""):
        return colour.lower()
    return USER_COLOUR_PALETTE[user.pk % len(USER_COLOUR_PALETTE)] if user.pk else "#eef2f5"


def tag_text_colour(background):
    """Choose the higher-contrast text colour for an arbitrary picker value."""
    channels = [int(background[index:index + 2], 16) / 255 for index in (1, 3, 5)]
    channels = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in channels]
    luminance = 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]
    return "#ffffff" if 1.05 / (luminance + 0.05) >= (luminance + 0.05) / 0.05 else "#111827"


def tag_border_colour(background, foreground):
    background_channels = [int(background[index:index + 2], 16) for index in (1, 3, 5)]
    foreground_channels = [int(foreground[index:index + 2], 16) for index in (1, 3, 5)]
    mixed = [round(background_value * 0.72 + foreground_value * 0.28)
             for background_value, foreground_value in zip(background_channels, foreground_channels)]
    return "#" + "".join(f"{value:02x}" for value in mixed)


def user_tag_html(user=None, fallback="", label=None, title=None, subtitle=None):
    """Render a compact, accessible attribution tag. A subtitle (such as the
    user's role) is shown on a second line inside the tag."""
    if not user:
        return format_html('<span class="user-tag user-tag--neutral">{}</span>', fallback or "—")
    name = label or user_display_name(user)
    if subtitle:
        name = format_html(
            '<span class="user-tag-name">{}</span><span class="user-tag-subtitle">{}</span>',
            name, subtitle,
        )
    background = user_colour(user)
    foreground = tag_text_colour(background)
    return format_html(
        '<span class="user-tag user-tag--custom" style="--user-tag-bg:{};--user-tag-fg:{};--user-tag-border:{}" title="{}">{}</span>',
        background, foreground, tag_border_colour(background, foreground),
        title or f"Login name: {user.get_username()}", name,
    )


def procedure_user_tag_html(user=None, fallback=""):
    if not user:
        return user_tag_html(fallback=fallback)
    return user_tag_html(
        user,
        label=user_initials(user),
        title=f"{user_display_name(user)} · Login name: {user.get_username()}",
    )


def recording_user_value_user(value, users=None):
    if not isinstance(value, dict) or not isinstance(value.get("user_id"), int):
        return None
    if users is not None:
        return users.get(value["user_id"])
    return get_user_model().objects.select_related("appearance").filter(pk=value["user_id"]).first()


def recording_user_value_plain(value, users=None, include_username=False, full_name=False):
    """Plain text for a "User or text" value: the linked user's initials, or
    full name when ``full_name`` is set, otherwise the stored text."""
    if isinstance(value, str):
        return value
    if not isinstance(value, dict):
        return ""
    user = recording_user_value_user(value, users)
    if user is not None:
        label = user_display_name(user) if full_name else user_initials(user)
        return f"{label} ({user.get_username()})" if include_username else label
    text = str(value.get("text") or value.get("username") or "").strip()
    return text


def recording_user_value_html(value, users=None, full_name=False):
    user = recording_user_value_user(value, users)
    if user is not None:
        return user_tag_html(user) if full_name else procedure_user_tag_html(user)
    return user_tag_html(fallback=recording_user_value_plain(value, users))


def user_tags_html(users):
    return format_html_join(" ", "{}", ((user_tag_html(user),) for user in users))


class UserChoiceField(forms.ModelChoiceField):
    """Keep selectors unambiguous while leading with the person's name."""

    def label_from_instance(self, user):
        name = user_display_name(user)
        username = user.get_username()
        return name if name == username else f"{name} ({username})"


class UserMultipleChoiceField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, user):
        name = user_display_name(user)
        username = user.get_username()
        return name if name == username else f"{name} ({username})"


class UserNameChoiceField(forms.ModelChoiceField):
    """Show only the person's name; the login name only when no name is set."""

    def label_from_instance(self, user):
        return user_display_name(user)


class UserNameMultipleChoiceField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, user):
        return user_display_name(user)


class _UserPickerOptionsMixin:
    """Expose each person's tag colours so the picker chips match user tags."""

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        user = getattr(value, "instance", None)
        if user is not None:
            background = user_colour(user)
            foreground = tag_text_colour(background)
            option["attrs"].update({
                "data-initials": user_initials(user),
                "data-bg": background,
                "data-fg": foreground,
                "data-border": tag_border_colour(background, foreground),
            })
        return option


class UserPickerSelect(_UserPickerOptionsMixin, forms.Select):
    pass


class UserPickerSelectMultiple(_UserPickerOptionsMixin, forms.SelectMultiple):
    pass


def use_user_picker(field, placeholder, empty_label=None):
    """Render a user choice field as the searchable picker (lab/user_picker.js)."""
    multiple = isinstance(field, forms.ModelMultipleChoiceField)
    if empty_label is not None and not multiple:
        field.empty_label = empty_label
    widget_class = UserPickerSelectMultiple if multiple else UserPickerSelect
    field.widget = widget_class(attrs={
        "data-user-picker": "multiple" if multiple else "single",
        "data-placeholder": placeholder,
    })
    field.widget.is_required = field.required
    # Re-assigning the queryset also refreshes the new widget's choices.
    field.queryset = field.queryset.select_related("appearance")
    return field

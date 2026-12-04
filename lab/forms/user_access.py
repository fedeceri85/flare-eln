from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import ValidationError

from ..access import CORE_ROLES, assignable_roles
from ..models import UserAppearance
from .project_ownership import ProjectOwnershipMixin
from ..user_display import UserMultipleChoiceField, random_user_colour, use_user_picker


ROLE_CHOICES = [
    ("read_only", "Read-only"),
    ("researcher", "Researcher"),
    ("lab_manager", "Lab Manager"),
    ("administrator", "Administrator"),
]
ROLE_GROUP_NAMES = {
    "read_only": "Read-only",
    "researcher": "Researchers",
    "lab_manager": "Lab Managers",
    "administrator": "Administrators",
}


def groups_for_permission(permission_name):
    app_label, codename = permission_name.split(".", 1)
    return Group.objects.filter(
        permissions__content_type__app_label=app_label,
        permissions__codename=codename,
    ).distinct()


def group_for_permission(permission_name, fallback_name):
    group = groups_for_permission(permission_name).order_by("pk").first()
    if group is not None:
        return group
    app_label, codename = permission_name.split(".", 1)
    permission = Permission.objects.get(
        content_type__app_label=app_label, codename=codename,
    )
    group, _ = Group.objects.get_or_create(name=fallback_name)
    group.permissions.add(permission)
    return group


def user_role(user):
    if user.is_superuser:
        return "administrator"
    for value, permission_name in reversed(list(CORE_ROLES.items())):
        if user.has_perm(permission_name):
            return value
    return "read_only"


class UserAccessForm(forms.ModelForm):
    role = forms.ChoiceField(choices=ROLE_CHOICES)
    can_use_ai = forms.BooleanField(
        required=False, label="AI Assistant user",
        help_text="Lab Managers and Administrators always have this.",
    )
    can_manage_lines_crossings = forms.BooleanField(
        required=False, label="Lines and Crossings Manager",
        help_text="Lab Managers and Administrators always have this.",
    )
    colour = forms.RegexField(
        regex=r"^#[0-9a-fA-F]{6}$",
        initial=random_user_colour,
        label="User tag colour",
        required=False,
        widget=forms.TextInput(attrs={"type": "color"}),
        error_messages={"invalid": "Choose a valid colour."},
    )
    password = forms.CharField(
        required=False,
        strip=False,
        widget=forms.PasswordInput,
        help_text="Required for a new account; optional when editing to reset the password.",
    )

    class Meta:
        model = get_user_model()
        fields = ["username", "first_name", "last_name", "email", "is_active"]

    def __init__(self, *args, actor, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor
        if self.instance.pk and self.instance.pk == actor.pk:
            # Nobody changes their own role or deactivates themselves.
            self.fields["role"].disabled = True
            self.fields["role"].help_text = "You cannot change your own role."
            self.fields["is_active"].disabled = True
            self.fields["is_active"].help_text = "You cannot deactivate your own account."
        else:
            allowed = assignable_roles(actor)
            self.fields["role"].choices = [c for c in ROLE_CHOICES if c[0] in allowed]
        if self.instance.pk:
            self.fields["role"].initial = user_role(self.instance)
            self.fields["can_manage_lines_crossings"].initial = self.instance.has_perm(
                "lab.manage_lines_crossings"
            )
            self.fields["can_use_ai"].initial = self.instance.has_perm(
                "flare_ai.use_assistant"
            )
            appearance, _created = UserAppearance.objects.get_or_create(user=self.instance)
            self.fields["colour"].initial = appearance.colour

    def clean_password(self):
        password = self.cleaned_data.get("password") or ""
        if not self.instance.pk and not password:
            raise ValidationError("Set an initial password for the new account.")
        if password:
            password_validation.validate_password(password, self.instance)
        return password

    def clean(self):
        cleaned = super().clean()
        if self.instance.pk == self.actor.pk:
            if cleaned.get("role") != user_role(self.actor):
                self.add_error("role", "You cannot change your own role.")
            if not cleaned.get("is_active", True):
                self.add_error("is_active", "You cannot deactivate your own account.")
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        password = self.cleaned_data.get("password")
        if password:
            user.set_password(password)
        if commit:
            user.save()
            self.save_access(user)
            appearance, _created = UserAppearance.objects.get_or_create(user=user)
            UserAppearance.objects.update_or_create(
                user=user,
                defaults={"colour": self.cleaned_data.get("colour") or appearance.colour},
            )
            user._state.fields_cache.pop("appearance", None)
        return user

    def save_access(self, user):
        core_groups = Group.objects.filter(
            permissions__content_type__app_label="lab",
            permissions__codename__in=[name.split(".", 1)[1] for name in CORE_ROLES.values()],
        ).distinct()
        user.groups.remove(*core_groups)
        role = self.cleaned_data["role"]
        user.groups.add(group_for_permission(CORE_ROLES[role], ROLE_GROUP_NAMES[role]))

        capabilities = [
            (
                "can_manage_lines_crossings",
                "lab.manage_lines_crossings",
                "Lines and Crossings Managers",
            ),
            (
                "can_use_ai",
                "flare_ai.use_assistant",
                getattr(settings, "FLARE_AI_GROUP_NAME", "").strip() or "FLARE AI users",
            ),
        ]
        for field, permission_name, fallback_name in capabilities:
            groups = groups_for_permission(permission_name)
            user.groups.remove(*groups)
            if self.cleaned_data.get(field):
                user.groups.add(group_for_permission(permission_name, fallback_name))
        for cache_name in ("_perm_cache", "_group_perm_cache", "_user_perm_cache"):
            if hasattr(user, cache_name):
                delattr(user, cache_name)


class ProjectMembersForm(ProjectOwnershipMixin, forms.Form):
    members = forms.ModelMultipleChoiceField(
        queryset=get_user_model().objects.none(),
        required=False,
        help_text="Members can work throughout this project. Experiment-only access is managed separately.",
    )

    def __init__(self, *args, project, actor=None, **kwargs):
        from ..access import eligible_collaborators

        super().__init__(*args, **kwargs)
        self.project = project
        self.fields["members"].__class__ = UserMultipleChoiceField
        self.fields["members"].queryset = eligible_collaborators()
        self.fields["members"].initial = project.members.all()
        use_user_picker(self.fields["members"], "Type a name to add a member")
        self.setup_ownership(project, actor)

    def clean(self):
        cleaned = super().clean()
        self.clean_ownership(cleaned.get("members"))
        return cleaned

    def save(self):
        self.project.members.set(self.cleaned_data["members"])
        self.save_ownership(self.project)
        return self.project

"""Central application roles and object-level access decisions."""

from functools import wraps

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db.models import Q


READ_ONLY = "lab.role_read_only"
RESEARCHER = "lab.role_researcher"
LAB_MANAGER = "lab.role_lab_manager"
ADMINISTRATOR = "lab.role_administrator"
MANAGE_USERS = "lab.manage_user_access"
MANAGE_LINES_CROSSINGS = "lab.manage_lines_crossings"
USE_SERVICES = "lab.use_services"
# Permission string only: lab must not import the optional flare_ai app.
USE_AI_ASSISTANT = "flare_ai.use_assistant"

CORE_ROLES = {
    "read_only": READ_ONLY,
    "researcher": RESEARCHER,
    "lab_manager": LAB_MANAGER,
    "administrator": ADMINISTRATOR,
}


def _authenticated(user):
    return bool(user and user.is_authenticated and user.is_active)


def is_administrator(user):
    return _authenticated(user) and (
        user.is_superuser or user.has_perm(ADMINISTRATOR)
    )


def is_lab_manager(user):
    return is_administrator(user) or (
        _authenticated(user) and user.has_perm(LAB_MANAGER)
    )


def is_researcher(user):
    return is_lab_manager(user) or (
        _authenticated(user) and user.has_perm(RESEARCHER)
    )


def is_read_only(user):
    return _authenticated(user) and not is_researcher(user)


# Roles a Lab Manager may assign; Administrators may assign any role.
LAB_MANAGER_ASSIGNABLE_ROLES = ("read_only", "researcher")


def has_full_user_admin(user):
    return is_administrator(user) and (
        user.is_superuser or user.has_perm(MANAGE_USERS)
    )


def can_manage_users(user):
    """Can open User access: Administrators fully, Lab Managers restricted."""
    return has_full_user_admin(user) or is_lab_manager(user)


def assignable_roles(user):
    if has_full_user_admin(user):
        return tuple(CORE_ROLES)
    if is_lab_manager(user):
        return LAB_MANAGER_ASSIGNABLE_ROLES
    return ()


def can_edit_user_access(actor, target):
    """Superusers are managed only in Django admin. Lab Managers may edit
    themselves and Researcher or Read-only accounts."""
    if target.is_superuser or not can_manage_users(actor):
        return False
    if has_full_user_admin(actor) or target.pk == actor.pk:
        return True
    return not is_lab_manager(target)


def can_manage_lines_crossings(user):
    return is_lab_manager(user) or (
        is_researcher(user) and user.has_perm(MANAGE_LINES_CROSSINGS)
    )


def can_use_services(user):
    """Add and modify Services records. Everyone can view Services; changing
    records needs the Services permission (Lab Managers and above always have
    it). A permission never lifts the Read-only restriction."""
    return is_lab_manager(user) or (
        is_researcher(user) and user.has_perm(USE_SERVICES)
    )


def can_use_ai(user):
    """Lab Managers and above always may; others need the AI capability."""
    return is_lab_manager(user) or (
        _authenticated(user) and user.has_perm(USE_AI_ASSISTANT)
    )


def can_manage_lab_settings(user):
    return is_lab_manager(user)


def can_manage_project_licences(user, record=None):
    """Protocols, species and procedure types under the project licence.

    ``record`` is accepted now so that per-protocol rules (for example, Lab
    Managers managing only their own protocols) can be added here later
    without changing callers.
    """
    return is_lab_manager(user)


def can_manage_workspace_settings(user):
    return is_administrator(user)


def can_modify_shared_records(user):
    return is_researcher(user)


def can_create_project(user):
    return is_researcher(user)


def can_modify_project(user, project):
    if is_lab_manager(user):
        return True
    if not is_researcher(user):
        return False
    # Service experiments are shared lab workflows. Every Researcher with the
    # Services permission can add and maintain their records; membership is
    # not used.
    if project.is_service:
        return can_use_services(user)
    if project.owner_id == user.pk or project.members.filter(pk=user.pk).exists():
        return True
    # Imported/legacy ordinary projects may pre-date authenticated ownership.
    return (
        not project.is_service
        and project.owner_id is None
        and not project.members.exists()
    )


def can_claim_project(user, project):
    """An ownerless ordinary project can be claimed by a researcher who is
    already a member, or by any researcher while it has no members.
    Saving its members then makes that researcher the owner."""
    return (
        is_researcher(user)
        and not project.is_service
        and project.owner_id is None
        and (
            not project.members.exists()
            or project.members.filter(pk=user.pk).exists()
        )
    )


def can_manage_project_members(user, project):
    # Services access comes from the Services permission, not membership.
    if project.is_service:
        return False
    return is_lab_manager(user) or (
        is_researcher(user) and project.owner_id == user.pk
    ) or can_claim_project(user, project)


def can_change_project_owner(user, project):
    """Lab Managers can set or clear the owner; an owner can hand it over."""
    if project.is_service:
        return False
    return is_lab_manager(user) or (
        is_researcher(user) and project.owner_id == user.pk
    )


def can_modify_experiment(user, experiment):
    if is_lab_manager(user):
        return True
    if not is_researcher(user):
        return False
    if experiment.project.is_service:
        return can_use_services(user)
    return (
        experiment.created_by_id == user.pk
        or experiment.members.filter(pk=user.pk).exists()
        or can_modify_project(user, experiment.project)
    )


def can_manage_experiment_members(user, experiment):
    return is_lab_manager(user) or (
        is_researcher(user)
        and user.pk in {experiment.created_by_id, experiment.project.owner_id}
    )


def eligible_collaborators():
    """Active non-superusers with a core role that permits research."""
    User = get_user_model()
    return User.objects.filter(is_active=True).filter(
        Q(is_superuser=True)
        | Q(user_permissions__codename__in={
            "role_researcher", "role_lab_manager", "role_administrator",
        })
        | Q(groups__permissions__codename__in={
            "role_researcher", "role_lab_manager", "role_administrator",
        })
    ).distinct().order_by("username")


def eligible_licence_managers():
    """Active accounts that can manage a project licence: Lab Managers and
    Administrators."""
    User = get_user_model()
    codenames = {"role_lab_manager", "role_administrator"}
    return User.objects.filter(is_active=True).filter(
        Q(is_superuser=True)
        | Q(user_permissions__codename__in=codenames)
        | Q(groups__permissions__codename__in=codenames)
    ).distinct().order_by("username")


def require(check, message="You do not have permission to perform this action."):
    if not check:
        raise PermissionDenied(message)


def permission_required(check):
    """Decorate a view with a request-based application permission check."""
    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            require(check(request.user))
            return view(request, *args, **kwargs)
        return wrapped
    return decorator

"""Central application roles and object-level access decisions."""

from functools import wraps

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.utils import timezone


READ_ONLY = "lab.role_read_only"
RESEARCHER = "lab.role_researcher"
LAB_MANAGER = "lab.role_lab_manager"
ADMINISTRATOR = "lab.role_administrator"
MANAGE_USERS = "lab.manage_user_access"
MANAGE_LINES_CROSSINGS = "lab.manage_lines_crossings"
USE_SERVICES = "lab.use_services"
ASSIGN_TASKS = "lab.assign_tasks"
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


def role_label(user):
    """Display name of the user's highest core role."""
    if is_administrator(user):
        return "Administrator"
    if is_lab_manager(user):
        return "Lab Manager"
    if is_researcher(user):
        return "Researcher"
    return "Read-only"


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


def can_assign_tasks(user):
    """Assign Needs attention tasks (from a problem or as free text) and dismiss
    any task. Lab Managers and above always may; Researchers need the Assign
    tasks permission."""
    return is_lab_manager(user) or (
        is_researcher(user) and user.has_perm(ASSIGN_TASKS)
    )


def can_use_ai(user):
    """Lab Managers and above always may; others need the AI capability."""
    return is_lab_manager(user) or (
        _authenticated(user) and user.has_perm(USE_AI_ASSISTANT)
    )


def can_manage_lab_settings(user):
    return is_lab_manager(user)


def can_manage_licence(user, licence):
    """Administrators manage every licence; a Lab Manager manages the licences
    they are the manager of, and may create new ones (``licence`` is None)."""
    if is_administrator(user):
        return True
    if not is_lab_manager(user):
        return False
    return licence is None or licence.manager_id == user.pk


def can_manage_project_licences(user, record=None):
    """Licences, protocols, species and procedure types under Project licence.

    Without a record this answers whether the user can open the pages at all.
    Protocols follow their licence; licence-independent protocols, species and
    procedure types are lab-wide and open to every Lab Manager.
    """
    if not is_lab_manager(user):
        return False
    from .models import ProjectLicence, Protocol

    if isinstance(record, ProjectLicence):
        return can_manage_licence(user, record)
    if isinstance(record, Protocol) and record.licence_id is not None:
        return can_manage_licence(user, record.licence)
    return True


def managed_licences(user):
    from .models import ProjectLicence

    if is_administrator(user):
        return ProjectLicence.objects.all()
    if not is_lab_manager(user):
        return ProjectLicence.objects.none()
    return ProjectLicence.objects.filter(manager=user)


def _licence_access(user):
    """Licence ids the user can work under, cached on the user object.

    ``all``: licences the user is registered on or manages.
    ``current``: of those, the ones they can act on now. An inactive or
    expired licence stays usable only by its manager.
    """
    cached = getattr(user, "_licence_access_cache", None)
    if cached is not None:
        return cached
    from .models import ProjectLicence

    all_ids, current_ids = set(), set()
    if _authenticated(user):
        today = timezone.localdate()
        rows = (
            ProjectLicence.objects
            .filter(Q(members=user) | Q(manager=user))
            .values_list("pk", "manager_id", "active", "expiry_date")
            .distinct()
        )
        for pk, manager_id, active, expiry_date in rows:
            all_ids.add(pk)
            current = active and (expiry_date is None or expiry_date >= today)
            if current or manager_id == user.pk:
                current_ids.add(pk)
    cached = {"all": frozenset(all_ids), "current": frozenset(current_ids)}
    try:
        user._licence_access_cache = cached
    except AttributeError:
        pass
    return cached


def clear_licence_access_cache(user):
    try:
        del user._licence_access_cache
    except AttributeError:
        pass


def user_licence_ids(user):
    return _licence_access(user)["all"]


def can_work_under_licence(user, licence):
    """Add or change animals on ``licence``'s protocols: Administrators always;
    Researchers and Lab Managers on current licences they are registered on or
    manage (an inactive or expired licence only for its manager)."""
    if is_administrator(user):
        return True
    if not is_researcher(user):
        return False
    return licence.pk in _licence_access(user)["current"]


def can_work_on_protocol(user, protocol):
    """Add or change animals on ``protocol``: add animals, procedures, detail
    edits, moves, archiving, and linking them to recordings."""
    if is_administrator(user):
        return True
    if not is_researcher(user):
        return False
    if protocol is None:
        return True
    current = _licence_access(user)["current"]
    if protocol.licence_id is None:
        # Licence-independent protocols apply to every licence.
        return bool(current)
    return protocol.licence_id in current


def workable_protocols(user):
    from .models import Protocol

    if is_administrator(user):
        return Protocol.objects.all()
    if not is_researcher(user):
        return Protocol.objects.none()
    current = _licence_access(user)["current"]
    if not current:
        return Protocol.objects.none()
    return Protocol.objects.filter(Q(licence__in=current) | Q(licence__isnull=True))


def can_modify_mouse(user, mouse):
    return can_work_on_protocol(user, mouse.protocol if mouse.protocol_id else None)


def can_link_mouse(user, mouse):
    """Add an animal to a recording. Kept separate from can_modify_mouse so the
    two rules can diverge."""
    return can_work_on_protocol(user, mouse.protocol if mouse.protocol_id else None)


def mice_outside_licences(user, mice, check=None):
    check = check or can_modify_mouse
    return [mouse for mouse in mice if not check(user, mouse)]


def licence_refusal_message(mice, action="change"):
    ids = ", ".join(str(mouse.mouse_id) for mouse in mice[:5])
    more = f" and {len(mice) - 5} more" if len(mice) > 5 else ""
    return (
        f"You can only {action} animals on project licences you are registered on. "
        f"Not allowed: {ids}{more}."
    )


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

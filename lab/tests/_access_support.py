from django.contrib.auth.models import Group


def _clear_permission_cache(user):
    for cache_name in ("_perm_cache", "_group_perm_cache", "_user_perm_cache"):
        if hasattr(user, cache_name):
            delattr(user, cache_name)


def grant_role(user, role):
    """Assign exactly one seeded FLARE core role in tests."""
    codenames = {
        "read_only": "role_read_only",
        "researcher": "role_researcher",
        "lab_manager": "role_lab_manager",
        "administrator": "role_administrator",
    }
    role_groups = Group.objects.filter(
        permissions__content_type__app_label="lab",
        permissions__codename__in=codenames.values(),
    ).distinct()
    user.groups.remove(*role_groups)
    group = Group.objects.get(
        permissions__content_type__app_label="lab",
        permissions__codename=codenames[role],
    )
    user.groups.add(group)
    _clear_permission_cache(user)
    return user


def grant_capability(user, codename):
    app_label, permission_codename = codename.split(".", 1)
    group = Group.objects.get(
        permissions__content_type__app_label=app_label,
        permissions__codename=permission_codename,
    )
    user.groups.add(group)
    _clear_permission_cache(user)
    return user

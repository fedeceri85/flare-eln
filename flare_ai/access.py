def user_can_use_ai(user):
    """Return whether an authenticated user has the additive AI capability."""
    if not user or not user.is_authenticated or not user.is_active:
        return False
    permission_filter = {
        "content_type__app_label": "flare_ai",
        "codename": "use_assistant",
    }
    return (
        user.user_permissions.filter(**permission_filter).exists()
        or user.groups.filter(permissions__content_type__app_label="flare_ai", permissions__codename="use_assistant").exists()
    )

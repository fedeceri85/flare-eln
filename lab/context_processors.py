from django.conf import settings

from .access import can_manage_lines_crossings, can_manage_users


def access(request):
    user = getattr(request, "user", None)
    return {
        "can_manage_lines_crossings": can_manage_lines_crossings(user),
        "can_manage_users": can_manage_users(user),
        "demo_mode": settings.FLARE_DEMO_MODE,
    }

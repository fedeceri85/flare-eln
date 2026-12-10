from functools import cache

from .access import can_manage_lines_crossings, can_manage_users


def access(request):
    user = getattr(request, "user", None)

    # Counted only if a template shows it (the header badge), at most once a request.
    @cache
    def open_task_count():
        from .tasks import open_task_count as count
        return count(user)

    return {
        "can_manage_lines_crossings": can_manage_lines_crossings(user),
        "can_manage_users": can_manage_users(user),
        "open_task_count": open_task_count,
    }

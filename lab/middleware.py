from django.core.exceptions import PermissionDenied

from .access import is_researcher


READ_ONLY_POST_ALLOWLIST = {
    "login",
    "logout",
    "password_change",
    "user_settings",
    "animal_report",
    "recording_report",
    "create_animal_share",
    "create_recording_share",
}

RESEARCHER_ONLY_ROUTES = {
    "add_mouse_licence_protocol",
    "add_litter_licence_protocol",
    "edit_selected_mice_licence_protocol",
    "delete_selected_mice_licence_protocol",
    "add_mouse",
    "add_litter",
    "edit_selected_mice",
    "delete_selected_mice",
    "add_mouse_all",
    "add_litter_all",
    "edit_selected_mice_all",
    "delete_selected_mice_all",
    "mouse_id_preview",
    "edit_mouse",
    "rename_mouse",
    "delete_mouse",
    "restore_mouse",
    "edit_mouse_procedure",
    "cancel_mouse_procedure",
    "delete_mouse_procedure",
}


class RolePermissionMiddleware:
    """Final safety net: viewers cannot reach unclassified mutation endpoints."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        match = request.resolver_match
        if (
            request.user.is_authenticated
            and match is not None
            and match.url_name in RESEARCHER_ONLY_ROUTES
            and not is_researcher(request.user)
        ):
            raise PermissionDenied
        if (
            request.method not in {"GET", "HEAD", "OPTIONS"}
            and request.user.is_authenticated
            and not is_researcher(request.user)
        ):
            if match is not None and match.url_name not in READ_ONLY_POST_ALLOWLIST:
                raise PermissionDenied
        return None

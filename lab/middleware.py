from urllib.parse import parse_qsl, urlencode

from django.core.exceptions import PermissionDenied

from .access import is_researcher


# Query parameter naming the summary a page reopens in the popup after an edit.
SUMMARY_POPUP_PARAM = "summary_popup"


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


class SummaryPopupMiddleware:
    """Take the popup-reopen marker out of the address before any view sees it.

    The page hands it to the popup script through ``request.summary_popup``
    instead. Otherwise views copy it into pagination, sort and rows-per-page
    links and into ``return_url`` values, and the popup reopens on later clicks.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.summary_popup = ""
        query = request.META.get("QUERY_STRING", "")
        if request.method in {"GET", "HEAD"} and SUMMARY_POPUP_PARAM in query:
            pairs = parse_qsl(query, keep_blank_values=True)
            reopen = [value for name, value in pairs if name == SUMMARY_POPUP_PARAM]
            if reopen:
                request.summary_popup = reopen[-1]
                request.META["QUERY_STRING"] = urlencode(
                    [(name, value) for name, value in pairs if name != SUMMARY_POPUP_PARAM]
                )
                request.__dict__.pop("GET", None)  # rebuild request.GET from the new query
        return self.get_response(request)

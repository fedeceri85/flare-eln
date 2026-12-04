"""Settings menu: one definition shared by the overview page and the sidebar.

``settings_sections(user)`` returns only the groups and items the user may
open. ``mark_current`` flags the item for the page being viewed.
"""
from django.conf import settings
from django.urls import reverse

from .access import (
    can_manage_lab_settings,
    can_manage_project_licences,
    can_manage_users,
    can_manage_workspace_settings,
    has_full_user_admin,
    is_researcher,
)


LICENCE_ROUTES = {"licence_table", "add_licence_item", "edit_licence_item", "delete_licence_item"}


def _item(title, description, url_name, routes=(), args=(), kind=None):
    return {
        "title": title,
        "description": description,
        "url": reverse(f"lab:{url_name}", args=args) if ":" not in url_name else reverse(url_name, args=args),
        "routes": {url_name.split(":")[-1], *routes},
        "kind": kind,
        "current": False,
    }


def settings_sections(user):
    groups = []

    if is_researcher(user):
        groups.append({"title": "Recording data", "items": [
            _item("Recording types", "Experiment types and their recording fields.", "recording_types",
                  routes={"add_recording_type", "edit_recording_type", "delete_recording_type",
                          "add_recording_field", "edit_recording_field"}),
            _item("Import templates", "Spreadsheet column templates for each experiment type.", "import_templates",
                  routes={"rename_import_template", "delete_import_template"}),
        ]})

    if can_manage_lab_settings(user):
        groups.append({"title": "Animals & genetics", "items": [
            _item("Genotype categories", "Genotype labels, ordering and availability.", "genotype_categories",
                  routes={"add_genotype_category", "edit_genotype_category"}),
            _item("Maintenance", "Find matching animal records and link recorded parent IDs.", "maintenance"),
        ]})

    if can_manage_project_licences(user):
        # Imported here: the views module imports this one indirectly.
        from .views.project_licence import LICENCE_TABLES
        groups.append({
            "title": "Project licence",
            "url": reverse("lab:project_licence_admin"),
            "routes": {"project_licence_admin"},
            "items": [
                _item(config["title"], config["description"], "licence_table", routes=LICENCE_ROUTES,
                      args=[kind], kind=kind)
                for kind, config in LICENCE_TABLES.items()
            ],
        })

    workspace = []
    if can_manage_workspace_settings(user):
        workspace.append(_item("Visualisation", "How animals are grouped in Procedure tables.", "visualisation_settings"))
        if getattr(settings, "FLARE_AI_ENABLED", False):
            workspace.append(_item("AI Assistant", "The AI assistant connection.", "flare_ai:ai_settings"))
    if workspace:
        groups.append({"title": "Workspace", "items": workspace})

    if can_manage_users(user):
        groups.append({"title": "People", "items": [
            _item(
                "User access",
                "Create accounts and assign roles and capabilities."
                if has_full_user_admin(user) else
                "Create and edit Researcher and Read-only accounts.",
                "users_page", routes={"add_user_access", "edit_user_access"},
            ),
        ]})

    return groups


def mark_current(groups, url_name, kind=None):
    """Flag the item (or group heading) matching the current route."""
    for group in groups:
        group["current"] = url_name in group.get("routes", ())
        for item in group["items"]:
            item["current"] = url_name in item["routes"] and (item["kind"] is None or item["kind"] == kind)
    return groups

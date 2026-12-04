from django import template

from ..settings_menu import mark_current, settings_sections

register = template.Library()


@register.inclusion_tag("lab/components/settings_sidebar.html", takes_context=True)
def settings_sidebar(context):
    request = context.get("request")
    match = getattr(request, "resolver_match", None)
    url_name = match.url_name if match else ""
    kind = match.kwargs.get("kind") if match else None
    groups = mark_current(settings_sections(request.user), url_name, kind) if request else []
    return {"groups": groups, "overview_current": url_name == "settings_page"}

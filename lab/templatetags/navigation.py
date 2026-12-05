from django import template
from django.conf import settings

from lab.access import is_researcher
from lab.navigation import build_navigation, contextual_url

register = template.Library()


@register.simple_tag
def app_version():
    return settings.FLARE_VERSION


@register.simple_tag(takes_context=True)
def is_embedded_page(context):
    """Pages opened inside the animal summary popup drop the app chrome."""
    request = context.get("request")
    return bool(request and request.GET.get("embed") == "1")


@register.simple_tag(takes_context=True)
def page_navigation(context):
    return build_navigation(context)


@register.simple_tag
def record_link(url, request):
    return contextual_url(url, request)


@register.filter
def nav_link_visible(link, user):
    """Every Settings card needs Researcher or above; read-only users reach
    their own settings from their name in the header instead. Checked here,
    not in build_navigation, so building navigation stays query-free."""
    return link.get("key") != "settings" or is_researcher(user)

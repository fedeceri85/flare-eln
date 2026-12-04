from django import template

from lab.user_display import procedure_user_tag_html, user_display_name, user_tag_html


register = template.Library()


@register.filter
def display_name(user):
    return user_display_name(user)


@register.simple_tag
def user_tag(user=None, fallback=""):
    return user_tag_html(user, fallback)


@register.simple_tag
def procedure_user_tag(user=None, fallback=""):
    return procedure_user_tag_html(user, fallback)

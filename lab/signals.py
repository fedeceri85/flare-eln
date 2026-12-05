from django.contrib.auth.signals import (
    user_logged_in,
    user_logged_out,
    user_login_failed,
)
from django.conf import settings
from django.contrib.auth.models import Group, Permission
from django.dispatch import receiver
from django.db import OperationalError, ProgrammingError, transaction
from django.db.models.signals import post_delete, post_save

from .models import LoginEvent, UserAppearance
from .models import RecordingDocument, RecordingImage, SpreadsheetImportImage


@receiver(post_save, sender=settings.AUTH_USER_MODEL, dispatch_uid="lab_default_researcher_role")
def assign_default_researcher_role(sender, instance, created, raw=False, **kwargs):
    """Give direct account creation the same collaborative default as before."""
    if not created or raw or instance.is_superuser:
        return
    try:
        group = Group.objects.filter(
            permissions__content_type__app_label="lab",
            permissions__codename="role_researcher",
        ).first()
    except (OperationalError, ProgrammingError):
        return
    if group is not None:
        instance.groups.add(group)


@receiver(post_save, sender=settings.AUTH_USER_MODEL, dispatch_uid="lab_create_user_appearance")
def create_user_appearance(sender, instance, created, raw=False, **kwargs):
    if created and not raw:
        try:
            UserAppearance.objects.get_or_create(user=instance)
        except (OperationalError, ProgrammingError):
            return


@receiver(post_save, sender=Group, dispatch_uid="lab_configured_ai_group_permission")
def grant_configured_ai_permission(sender, instance, created, raw=False, **kwargs):
    """Provision the configured compatibility group; checks use the permission."""
    if raw or instance.name != getattr(settings, "FLARE_AI_GROUP_NAME", "").strip():
        return
    try:
        permission = Permission.objects.filter(
            content_type__app_label="flare_ai", codename="use_assistant",
        ).first()
    except (OperationalError, ProgrammingError):
        return
    if permission is not None:
        instance.permissions.add(permission)


@receiver(post_delete, sender=RecordingImage, dispatch_uid="lab_recording_image_deleted")
@receiver(post_delete, sender=SpreadsheetImportImage, dispatch_uid="lab_import_image_deleted")
def remove_recording_image_file(sender, instance, **kwargs):
    from .recording_images import delete_image_file
    transaction.on_commit(lambda: delete_image_file(instance))


@receiver(post_delete, sender=RecordingDocument, dispatch_uid="lab_recording_document_deleted")
def remove_recording_document_file(sender, instance, **kwargs):
    from .recording_images import delete_document_file
    transaction.on_commit(lambda: delete_document_file(instance))


def request_ip_address(request):
    if request is None:
        return None

    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR", "")

    if forwarded_for:
        return forwarded_for.split(",")[0].strip() or None

    return request.META.get("REMOTE_ADDR") or None


def request_user_agent(request):
    if request is None:
        return ""

    return request.META.get("HTTP_USER_AGENT", "")


def credential_username(credentials):
    username = credentials.get("username") or credentials.get("email") or ""

    if username:
        return str(username)

    for key, value in credentials.items():
        if key != "password" and value:
            return str(value)

    return ""


def create_login_event(event_type, request, user=None, username=""):
    if user is not None and hasattr(user, "is_authenticated"):
        if not user.is_authenticated:
            user = None

    if user is not None and not username:
        username = user.get_username()

    LoginEvent.objects.create(
        event_type=event_type,
        user=user,
        username=username,
        ip_address=request_ip_address(request),
        user_agent=request_user_agent(request),
    )


@receiver(user_logged_in, dispatch_uid="lab_login_event_logged_in")
def record_login(sender, request, user, **kwargs):
    create_login_event(LoginEvent.LOGIN, request, user=user)


@receiver(user_logged_out, dispatch_uid="lab_login_event_logged_out")
def record_logout(sender, request, user, **kwargs):
    create_login_event(LoginEvent.LOGOUT, request, user=user)


@receiver(user_login_failed, dispatch_uid="lab_login_event_login_failed")
def record_failed_login(sender, credentials, request, **kwargs):
    create_login_event(
        LoginEvent.FAILED,
        request,
        username=credential_username(credentials),
    )

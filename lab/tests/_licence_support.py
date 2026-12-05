"""Test-only project licence membership.

Most feature tests predate per-licence permissions and create users and
protocols in any order. To keep them focused on their own feature, every
user is registered on every project licence while tests run. Tests of the
licence rules themselves use ``StrictLicenceMembership`` to switch this off
and set memberships explicitly.
"""
from django.contrib.auth import get_user_model
from django.db.models.signals import post_save

from ..models import ProjectLicence

_state = {"enabled": True}


def _register_users_on_new_licence(sender, instance, created, raw=False, **kwargs):
    if created and not raw and _state["enabled"]:
        instance.members.add(*get_user_model().objects.all())


def _register_new_user_on_licences(sender, instance, created, raw=False, **kwargs):
    if created and not raw and _state["enabled"]:
        instance.project_licences.add(*ProjectLicence.objects.all())


post_save.connect(_register_users_on_new_licence, sender=ProjectLicence, dispatch_uid="tests-licence-auto-members")
post_save.connect(_register_new_user_on_licences, sender=get_user_model(), dispatch_uid="tests-user-auto-licences")


class StrictLicenceMembership:
    """Mixin for test classes that set licence memberships explicitly."""

    @classmethod
    def setUpClass(cls):
        _state["enabled"] = False
        try:
            super().setUpClass()
        except Exception:
            _state["enabled"] = True
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            super().tearDownClass()
        finally:
            _state["enabled"] = True

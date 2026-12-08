from datetime import date, datetime, time

from django.contrib.auth import get_user_model
from django.utils import timezone

from lab.models import SharedLink
from lab.tests._access_support import grant_role

ROUND = date(2026, 11, 30)       # Monday: codes made 30 Nov – 6 Dec …
NEXT_ROUND = date(2026, 12, 7)   # … are voted on 7 – 13 Dec.
TODAY = date(2026, 12, 9)        # a Wednesday in the voting week


def make_code(code, made=date(2026, 12, 2), by=None):
    link = SharedLink.objects.create(kind=code[0], code=code, lookup_key=code.replace("-", ""), created_by=by)
    # created_at is auto_now_add; backdate it to the week under test.
    made_at = timezone.make_aware(datetime.combine(made, time(12)))
    SharedLink.objects.filter(pk=link.pk).update(created_at=made_at)
    return link


def make_user(username, role="researcher"):
    return grant_role(get_user_model().objects.create_user(username=username), role)

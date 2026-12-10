from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.http import Http404
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from ..access import is_read_only


@require_POST
def demo_login(request):
    """Sign in as the demo account with one click (demo sites only)."""
    if not settings.FLARE_DEMO_MODE:
        raise Http404
    user = get_user_model().objects.filter(
        username=settings.FLARE_DEMO_USERNAME, is_active=True,
    ).first()
    # Only ever a Read-only account, even if the setting names someone else.
    if user is None or not is_read_only(user):
        messages.error(request, "The demo account is not set up yet. See docs/demo.md.")
        return redirect("lab:login")
    login(request, user)
    next_url = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        next_url = ""
    return redirect(next_url or "lab:home")

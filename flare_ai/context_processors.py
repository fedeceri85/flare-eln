from django.conf import settings

from .access import user_can_use_ai
from .models import DEFAULT_ASSISTANT_NAME, AIProviderSettings


def assistant(request):
    enabled = bool(
        getattr(settings, "FLARE_AI_ENABLED", False)
        and user_can_use_ai(request.user)
    )
    assistant_name = DEFAULT_ASSISTANT_NAME
    if enabled:
        try:
            assistant_name = AIProviderSettings.singleton().assistant_name.strip() or DEFAULT_ASSISTANT_NAME
        except Exception:
            pass
    return {
        "flare_ai_enabled": enabled,
        "flare_ai_assistant_name": assistant_name,
    }

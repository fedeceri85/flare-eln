from django.apps import AppConfig


class FlareFunConfig(AppConfig):
    """A hidden share-code voting game, served only when FLARE_FUN_ENABLED is set.

    It reads share codes from lab but never writes lab data, and lab never
    imports it: removing this folder and its settings/URL lines removes it."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "flare_fun"
    verbose_name = "FLARE fun"

"""Django app configuration for DevFactory"""

from django.apps import AppConfig


class DevFactoryConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "astraforge.devfactory"
    label = "devfactory"
    verbose_name = "DevFactory Multi-Agent Orchestration"

    def ready(self):
        """
        Import signals and perform app initialization.
        """
        # Import signals if any
        # from . import signals
        pass

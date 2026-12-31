from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = "accounts"

    def ready(self):
        # Registers the project-wide system checks.
        from config import checks  # noqa: F401

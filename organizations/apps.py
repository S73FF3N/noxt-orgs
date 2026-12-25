from django.apps import AppConfig


class OrganizationsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "organizations"
    verbose_name = "Organisationen"

    def ready(self):
        from .joining import connect_login_signal

        connect_login_signal()

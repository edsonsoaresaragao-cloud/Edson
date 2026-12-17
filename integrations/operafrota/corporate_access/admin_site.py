from django.contrib.admin import AdminSite
from django.contrib.admin.apps import AdminConfig


class CorporateAdminSite(AdminSite):
    site_header = "Administração OperaFrota"
    site_title = "OperaFrota"

    def has_permission(self, request):
        from .security import is_verified

        return (
            super().has_permission(request)
            and request.user.is_superuser
            and is_verified(request.user)
        )


class CorporateAdminConfig(AdminConfig):
    default_site = "corporate_access.admin_site.CorporateAdminSite"

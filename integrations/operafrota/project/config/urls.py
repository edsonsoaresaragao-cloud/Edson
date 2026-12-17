from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.contrib.auth import views as auth_views
from django.urls import reverse_lazy
from corporate_access import views as corporate_views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("contas/", include("accounts.urls")),
    path("login/", corporate_views.sign_in, name="login"),
    path("logout/", corporate_views.sign_out, name="logout"),
    path(
        "senha/",
        auth_views.PasswordChangeView.as_view(
            template_name="registration/password_change.html",
            success_url=reverse_lazy("dashboard"),
        ),
        name="password_change",
    ),
    path("recuperar/", corporate_views.recover, name="password_reset"),
    path("", include("dashboards.urls")),
    path("veiculos/", include("vehicles.urls")),
    path("acompanhamento/", include("tracking.urls")),
    path("importacoes/", include("imports_app.urls")),
    path("fornecedores/", include("suppliers.urls")),
    path("administracao/", include("operations.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

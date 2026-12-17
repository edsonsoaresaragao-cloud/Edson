from django.http import HttpResponse
from django.urls import include, path
from corporate_access.views import health


def business(request):
    if not request.user.has_perm("auth.view_user"):
        return HttpResponse("Acesso restrito à carteira autorizada.", status=403)
    return HttpResponse("Carteira de teste sintética")


urlpatterns = [
    path("acesso/", include("corporate_access.urls")),
    path("healthz", health),
    path("", business),
    path("admin/", business),
    path("accounts/login/", business),
    path("acesso/carteira/", business),
    path("static/carteira/", business),
    path("api/episodios/", business),
    path("media/anexo.jpg", business),
]

from django.urls import include, path
from corporate_access.views import health

urlpatterns = [
    path("acesso/", include("corporate_access.urls")),
    path("healthz", health),
    path("", include("config.urls")),
]

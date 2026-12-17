from django.urls import path
from . import views

app_name = "operations"
urlpatterns = [
    path("", views.admin_center, name="admin_center"),
    path("rede/", views.network_import, name="network_import"),
    path("nps/", views.nps_import, name="nps_import"),
]

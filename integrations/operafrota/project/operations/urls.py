from django.urls import path, re_path
from . import views, registry_views, technician_views

app_name = "operations"
urlpatterns = [
    path("", views.admin_center, name="admin_center"),
    path("rede/", views.network_import, name="network_import"),
    path("nps/", views.nps_import, name="nps_import"),
    path("base-unica/", registry_views.supplier_registry, name="supplier_registry"),
    path("tecnicos/", technician_views.technician_list, name="technicians"),
    path("tecnicos/novo/", technician_views.technician_edit, name="technician_create"),
    path(
        "tecnicos/<int:pk>/", technician_views.technician_edit, name="technician_edit"
    ),
    path(
        "base-unica/exportar/",
        registry_views.supplier_registry_export,
        name="supplier_registry_export",
    ),
    re_path(
        r"^base-unica/(?P<tax_id>[0-9]{14})/$",
        registry_views.supplier_reference_review,
        name="supplier_reference_review",
    ),
]

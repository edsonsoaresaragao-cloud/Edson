from django.urls import path
from .technician_views import technician_panel, technician_panel_detail
from .views import dashboard

urlpatterns = [
    path("", dashboard, name="dashboard"),
    path("painel-tecnicos/", technician_panel, name="technician_panel"),
    path(
        "painel-tecnicos/sem-tecnico/",
        technician_panel_detail,
        name="technician_panel_unlinked",
    ),
    path(
        "painel-tecnicos/<int:pk>/",
        technician_panel_detail,
        name="technician_panel_detail",
    ),
]

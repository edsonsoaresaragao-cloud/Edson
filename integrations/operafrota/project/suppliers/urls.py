from django.urls import path
from . import views

app_name = "suppliers"
urlpatterns = [
    path("", views.supplier_list, name="list"),
    path("quadro/", views.board, name="board"),
    path("evolucao/", views.evolution, name="evolution"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/responsavel/", views.owner_update, name="owner_update"),
    path("visitas/nova/", views.visit_create, name="visit_create"),
    path("nps/", views.nps_list, name="nps"),
]

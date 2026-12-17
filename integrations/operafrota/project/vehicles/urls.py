from django.urls import path
from . import views

app_name = "vehicles"
urlpatterns = [
    path("", views.list_episodes, name="list"),
    path("novo/", views.vehicle_create, name="create"),
    path("exportar.csv", views.export_csv, name="export_csv"),
]

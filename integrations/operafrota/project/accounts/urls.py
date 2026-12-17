from django.urls import path
from . import views

app_name = "accounts"
urlpatterns = [
    path("responsaveis/", views.responsibles, name="responsibles"),
    path("usuarios/", views.user_list, name="users"),
    path("usuarios/novo/", views.user_create, name="user_create"),
    path("usuarios/<int:pk>/status/", views.user_toggle, name="user_toggle"),
]

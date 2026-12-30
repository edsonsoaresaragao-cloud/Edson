from django.urls import path
from . import views

app_name = "imports_app"
urlpatterns = [
    path("", views.upload, name="upload"),
    path("historico/", views.history, name="history"),
    path("<int:pk>/confirmar/", views.confirm_import, name="confirm"),
]

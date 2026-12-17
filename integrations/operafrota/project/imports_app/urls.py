from django.urls import path
from . import views

app_name = "imports_app"
urlpatterns = [
    path("", views.upload, name="upload"),
    path("<int:pk>/confirmar/", views.confirm_import, name="confirm"),
]

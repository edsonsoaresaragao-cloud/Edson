from django.urls import path, re_path
from . import views

app_name = "corporate_access"
urlpatterns = [
    path("entrar/", views.sign_in, name="login"),
    path("cadastro/", views.register, name="register"),
    path("recuperar/", views.recover, name="recover"),
    path("sair/", views.sign_out, name="logout"),
    re_path(r"^confirmar/(?P<token>[A-Za-z0-9_-]{43})/$", views.verify, name="verify"),
    re_path(r"^redefinir/(?P<token>[A-Za-z0-9_-]{43})/$", views.reset, name="reset"),
]

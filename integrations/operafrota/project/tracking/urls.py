from django.urls import path
from . import views

app_name = "tracking"
urlpatterns = [
    path("novo/", views.episode_create, name="create"),
    path("fotos/<int:pk>/", views.photo, name="photo"),
    path("<int:pk>/", views.episode_detail, name="detail"),
    path("<int:pk>/atualizar/", views.quick_update, name="quick_update"),
    path("<int:pk>/finalizar/", views.finish, name="finish"),
    path("<int:pk>/reabrir/", views.reopen, name="reopen"),
]

from django.conf import settings
from django.db import models


class Team(models.Model):
    name = models.CharField("nome", max_length=100, unique=True)
    active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class UserProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )
    team = models.ForeignKey(Team, null=True, blank=True, on_delete=models.SET_NULL)
    region = models.ForeignKey(
        "vehicles.Region", null=True, blank=True, on_delete=models.SET_NULL
    )
    can_create_case = models.BooleanField(default=False)
    access_deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    def __str__(self):
        return self.user.get_full_name() or self.user.username

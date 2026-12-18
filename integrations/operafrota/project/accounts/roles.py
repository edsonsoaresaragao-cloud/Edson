"""Application administrators are assigned explicitly by an existing administrator."""

from django.contrib.auth.models import User
from django.db.models import Q

ADMINISTRATOR_GROUP = "ADMINISTRADOR"


def is_operafrota_admin(user):
    return bool(
        user.is_authenticated
        and user.is_active
        and (user.is_superuser or user.groups.filter(name=ADMINISTRATOR_GROUP).exists())
    )


def active_administrators():
    members = User.objects.filter(groups__name=ADMINISTRATOR_GROUP).values("pk")
    return User.objects.filter(is_active=True).filter(
        Q(is_superuser=True) | Q(pk__in=members)
    )

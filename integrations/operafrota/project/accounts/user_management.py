"""Account safeguards shared by the user editor and deletion confirmation."""

import uuid

from django.contrib.auth.models import User
from django.utils import timezone

from audits.models import AuditEvent
from corporate_access.models import CorporateIdentity, MailChallenge
from .models import UserProfile
from .roles import ADMINISTRATOR_GROUP, active_administrators, is_operafrota_admin


def manageable_users():
    archived = UserProfile.objects.filter(access_deleted_at__isnull=False)
    return User.objects.exclude(pk__in=archived.values("user_id"))


def status_block_reason(actor, user, active):
    if active:
        return ""
    if actor.pk == user.pk:
        return "Você não pode desativar sua própria conta."
    if (
        user.is_superuser
        and user.is_active
        and not User.objects.filter(is_superuser=True, is_active=True)
        .exclude(pk=user.pk)
        .exists()
    ):
        return "Não é possível desativar o último administrador ativo."
    if (
        is_operafrota_admin(user)
        and not active_administrators().exclude(pk=user.pk).exists()
    ):
        return "Não é possível desativar o último administrador ativo."
    return ""


def deletion_block_reason(actor, user):
    if actor.pk == user.pk:
        return "Você não pode excluir sua própria conta."
    if user.is_superuser or any(
        group.name == ADMINISTRATOR_GROUP for group in user.groups.all()
    ):
        return "Contas de administrador são protegidas e não podem ser excluídas."
    return ""


def delete_access(actor, user):
    """Called inside the deletion transaction with the target user row locked."""
    before = user_snapshot(user)
    now = timezone.now()
    profile, _ = UserProfile.objects.get_or_create(user=user)
    profile.access_deleted_at = now
    profile.save(update_fields=["access_deleted_at"])

    # Retain the user PK and display name for all historical and assignment FKs.
    if not user.get_full_name().strip():
        user.first_name = user.username
    user.username = f"excluido_{user.pk}_{uuid.uuid4().hex}"
    user.email = ""
    user.is_active = False
    user.is_staff = False
    user.set_unusable_password()
    user.save(
        update_fields=[
            "username",
            "first_name",
            "email",
            "is_active",
            "is_staff",
            "password",
        ]
    )
    user.groups.clear()
    user.user_permissions.clear()
    CorporateIdentity.objects.filter(user=user).update(
        email=f"{user.username}@deleted.invalid", verified_at=None
    )
    MailChallenge.objects.filter(user=user, used_at__isnull=True).update(used_at=now)
    AuditEvent.log(
        actor,
        "user.delete",
        user,
        before,
        {
            **user_snapshot(user),
            "access_deleted_at": now.isoformat(),
            "history_preserved": True,
        },
    )


def user_snapshot(user):
    return {
        "username": user.username,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "is_active": user.is_active,
        "groups": list(user.groups.order_by("name").values_list("name", flat=True)),
    }

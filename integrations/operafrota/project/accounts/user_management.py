"""Account safeguards shared by the user editor and deletion confirmation."""

from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import User
from django.db.models import Q

from audits.models import AuditEvent
from imports_app.models import ImportJob
from suppliers.models import SupplierVisit
from tracking.models import Episode, Update, UpdatePhoto
from vehicles.models import Supplier
from .roles import active_administrators, is_operafrota_admin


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
    if reason := status_block_reason(actor, user, False):
        return reason.replace("desativar", "excluir")
    # Include archived records: deleting a user must not erase authorship or
    # silently remove workshop/episode assignments through SET_NULL relations.
    records = [
        Episode.all_objects.filter(Q(created_by=user) | Q(assigned_to=user)),
        Supplier.all_objects.filter(owner=user),
        Update.objects.filter(
            Q(author=user) | Q(assignee_before=user) | Q(assignee_after=user)
        ),
        UpdatePhoto.objects.filter(uploaded_by=user),
        SupplierVisit.objects.filter(visited_by=user),
        ImportJob.objects.filter(user=user),
        AuditEvent.objects.filter(user=user),
        LogEntry.objects.filter(user=user),
    ]
    if any(query.exists() for query in records):
        return (
            "Este usuário possui histórico ou carteira vinculada. "
            "Desative o acesso em Editar para preservar os registros."
        )
    return ""


def user_snapshot(user):
    return {
        "username": user.username,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "is_active": user.is_active,
        "groups": list(user.groups.order_by("name").values_list("name", flat=True)),
    }

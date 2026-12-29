from django.contrib.auth.decorators import (
    login_required,
    user_passes_test,
    permission_required,
)
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST
from audits.models import AuditEvent
from corporate_access.models import CorporateIdentity, MailChallenge
from .forms import UserCreateForm, UserEditForm
from .user_management import (
    delete_access,
    deletion_block_reason,
    manageable_users,
    status_block_reason,
    user_snapshot,
)
from .roles import is_operafrota_admin as admin_only, active_administrators


def protect_superuser(actor, target):
    if target.is_superuser and not actor.is_superuser:
        raise PermissionDenied("Esta conta é protegida. Use uma conta de superusuário.")


@login_required
@permission_required("tracking.view_episode", raise_exception=True)
def responsibles(request):
    today = timezone.localdate()
    users = User.objects.filter(is_active=True)
    if not request.user.has_perm("tracking.view_all_episodes"):
        users = users.filter(pk=request.user.pk)
    users = users.annotate(
        portfolio=Count(
            "assigned_episodes",
            filter=Q(
                assigned_episodes__closed_at__isnull=True,
                assigned_episodes__is_deleted=False,
            ),
            distinct=True,
        ),
        updated=Count(
            "assigned_episodes",
            filter=Q(assigned_episodes__last_update_at__date=today),
            distinct=True,
        ),
        finished=Count(
            "assigned_episodes",
            filter=Q(assigned_episodes__closed_at__date=today),
            distinct=True,
        ),
    )
    return render(request, "accounts/responsibles.html", {"users": users})


@user_passes_test(admin_only)
def user_list(request):
    users = (
        manageable_users().prefetch_related("groups").order_by("first_name", "username")
    )
    for user in users:
        user.can_delete_access = not deletion_block_reason(request.user, user)
    return render(
        request,
        "accounts/users.html",
        {"users": users},
    )


@user_passes_test(admin_only)
def user_create(request):
    form = UserCreateForm(request.POST or None)
    if form.is_valid():
        form.save()
        messages.success(request, "Usuário criado.")
        return redirect("accounts:users")
    return render(
        request, "tracking/form.html", {"form": form, "title": "Novo usuário"}
    )


@user_passes_test(admin_only)
@require_POST
@transaction.atomic
def user_toggle(request, pk):
    u = get_object_or_404(manageable_users().select_for_update(), pk=pk)
    protect_superuser(request.user, u)
    if reason := status_block_reason(request.user, u, not u.is_active):
        messages.error(request, reason)
    elif not u.is_superuser:
        before = user_snapshot(u)
        u.is_active = not u.is_active
        u.save(update_fields=["is_active"])
        AuditEvent.log(request.user, "user.status", u, before, user_snapshot(u))
        messages.success(request, "Status do usuário atualizado.")
    return redirect("accounts:users")


@user_passes_test(admin_only)
@require_http_methods(["GET", "POST"])
@transaction.atomic
def user_edit(request, pk):
    if request.method == "POST":
        # Serialize administrator status changes before locking the target row.
        list(active_administrators().select_for_update().order_by("pk"))
    user = get_object_or_404(manageable_users().select_for_update(), pk=pk)
    protect_superuser(request.user, user)
    before = user_snapshot(user)
    form = UserEditForm(
        request.POST if request.method == "POST" else None,
        instance=user,
        actor=request.user,
    )
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                user = form.save()
                if before["email"] != user.email:
                    CorporateIdentity.objects.update_or_create(
                        user=user, defaults={"email": user.email, "verified_at": None}
                    )
                    MailChallenge.objects.filter(
                        user=user, used_at__isnull=True
                    ).update(used_at=timezone.now())
                AuditEvent.log(
                    request.user, "user.update", user, before, user_snapshot(user)
                )
        except IntegrityError:
            form.add_error(
                None,
                "Usuário ou e-mail já utilizado. Confira os dados e tente novamente.",
            )
        else:
            messages.success(request, "Usuário atualizado.")
            if before["email"] != user.email:
                messages.info(
                    request, "O novo e-mail precisa ser confirmado no próximo acesso."
                )
            return redirect("accounts:users")
    return render(
        request, "accounts/user_edit.html", {"form": form, "edited_user": user}
    )


@user_passes_test(admin_only)
@require_http_methods(["GET", "POST"])
@transaction.atomic
def user_delete(request, pk):
    if request.method == "POST":
        list(active_administrators().select_for_update().order_by("pk"))
    user = get_object_or_404(manageable_users().select_for_update(), pk=pk)
    protect_superuser(request.user, user)
    blocked = deletion_block_reason(request.user, user)
    if request.method == "POST" and not blocked:
        try:
            with transaction.atomic():
                delete_access(request.user, user)
        except IntegrityError:
            user.refresh_from_db()
            blocked = (
                "Não foi possível concluir a exclusão. Nenhuma alteração foi aplicada. "
                "Tente novamente."
            )
        else:
            messages.success(
                request,
                "Acesso excluído. O e-mail e o nome de usuário estão disponíveis para um novo cadastro.",
            )
            return redirect("accounts:users")
    return render(
        request, "accounts/user_delete.html", {"deleted_user": user, "blocked": blocked}
    )

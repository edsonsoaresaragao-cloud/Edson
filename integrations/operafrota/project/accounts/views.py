from django.contrib.auth.decorators import (
    login_required,
    user_passes_test,
    permission_required,
)
from django.contrib.auth.models import User
from django.db.models import Count, Q
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.utils import timezone
from .forms import UserCreateForm


def admin_only(u):
    return u.is_authenticated and u.is_superuser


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
    return render(
        request,
        "accounts/users.html",
        {"users": User.objects.order_by("first_name", "username")},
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
def user_toggle(request, pk):
    u = get_object_or_404(User, pk=pk)
    if request.method == "POST" and not u.is_superuser:
        u.is_active = not u.is_active
        u.save(update_fields=["is_active"])
        messages.success(request, "Status do usuário atualizado.")
    return redirect("accounts:users")

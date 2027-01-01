from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import get_object_or_404, redirect, render
from django.http import FileResponse, Http404
from django.contrib.auth import get_user_model
from .forms import EpisodeForm, UpdateForm, CloseForm
from .models import Episode, UpdatePhoto
from .services import register_update, close_episode, reopen_episode
from accounts.access import visible_episodes, visible_suppliers
from vehicles.technicians import with_technician_names
from .navigation import episode_navigation
from .vehicle_details import rac_vehicle_details, supplier_service_details
from .deliveries import confirm_delivery, with_delivery_flags


@login_required
@permission_required("tracking.add_episode", raise_exception=True)
def episode_create(request):
    form = EpisodeForm(request.POST or None)
    if not request.user.has_perm("tracking.view_all_episodes"):
        form.fields["vehicle"].queryset = form.fields["vehicle"].queryset.filter(
            pk__in=visible_episodes(request.user).values("vehicle_id")
        )
        form.fields["supplier"].queryset = visible_suppliers(request.user)
        form.fields["assigned_to"].initial = request.user.pk
        form.fields["assigned_to"].queryset = form.fields[
            "assigned_to"
        ].queryset.filter(pk=request.user.pk)
        form.fields["assigned_to"].disabled = True
    if form.is_valid():
        e = form.save(commit=False)
        e.created_by = request.user
        e.save()
        messages.success(request, "Acompanhamento cadastrado.")
        return redirect("tracking:detail", e.pk)
    return render(
        request, "tracking/form.html", {"form": form, "title": "Novo acompanhamento"}
    )


@login_required
@permission_required("tracking.view_episode", raise_exception=True)
def episode_detail(request, pk):
    e = get_object_or_404(
        with_delivery_flags(with_technician_names(visible_episodes(request.user)))
        .select_related("vehicle", "supplier", "status", "assigned_to"),
        pk=pk,
    )
    order = "asc" if request.GET.get("ordem") == "asc" else "desc"
    updates = e.updates.all().order_by(
        *(["created_at", "pk"] if order == "asc" else ["-created_at", "-pk"])
    )
    return render(
        request,
        "tracking/detail.html",
        {
            "episode": e,
            "updates": updates,
            "order": order,
            "rac_vehicle_details": rac_vehicle_details(e),
            "supplier_service_details": supplier_service_details(e),
            **episode_navigation(request, e),
        },
    )


@login_required
@permission_required("tracking.add_update", raise_exception=True)
def quick_update(request, pk):
    e = get_object_or_404(
        with_delivery_flags(visible_episodes(request.user)),
        pk=pk, closed_at__isnull=True,
    )
    navigation = episode_navigation(request, e)
    can_assign = request.user.has_perm("tracking.change_episode")
    confirming = request.method == "POST" and request.POST.get("confirm_delivery") == "1"
    data = request.POST.copy() if request.method == "POST" else None
    if confirming and not data.get("comment", "").strip():
        data["comment"] = "Entrega confirmada."
    form = UpdateForm(
        data, request.FILES or None,
        initial={
            "status": e.status_id,
            "assigned_to": e.assigned_to_id,
            "expected_at": e.expected_at,
            "next_action_at": e.next_action_at,
        },
    )
    if not can_assign:
        form.fields["assigned_to"].queryset = get_user_model().objects.filter(pk=e.assigned_to_id)
        form.fields["assigned_to"].disabled = True
    if form.is_valid():
        values = {
            "episode": e,
            "user": request.user,
            "comment": form.cleaned_data["comment"],
            "status": form.cleaned_data["status"],
            "assignee_marker": can_assign,
            "assignee": form.cleaned_data["assigned_to"],
            "expected_marker": True,
            "expected": form.cleaned_data["expected_at"],
            "next_action": form.cleaned_data["next_action_at"],
            "origin": "mobile" if request.POST.get("mobile") else "web",
            "contact_name": form.cleaned_data["contact_name"],
            "contact_phone": form.cleaned_data["contact_phone"],
            "contact_role": form.cleaned_data["contact_role"],
        }
        try:
            with transaction.atomic():
                if confirming:
                    up, created = confirm_delivery(**values)
                else:
                    up, created = register_update(**values), True
                photo = form.cleaned_data.get("photos")
                if photo and created:
                    UpdatePhoto.objects.create(update=up, image=photo, uploaded_by=request.user)
        except ValidationError as error:
            form.add_error(None, error)
        else:
            if confirming:
                if created:
                    messages.success(request, "Entrega confirmada e incluída em Entregas do dia.")
                else:
                    messages.info(request, "A entrega desta placa e SS já foi confirmada hoje.")
            else:
                messages.success(request, "Atualização registrada com histórico.")
            return redirect(navigation["episode_detail_url"])
    return render(
        request,
        "tracking/quick_update.html",
        {
            "form": form, "episode": e,
            "delivery_confirmed_today": e.delivery_confirmations.filter(
                confirmed_date=timezone.localdate(),
                confirmed_update__isnull=False,
            ).exists(),
            **navigation,
        },
    )


@login_required
@permission_required("tracking.change_episode", raise_exception=True)
def finish(request, pk):
    e = get_object_or_404(visible_episodes(request.user), pk=pk, closed_at__isnull=True)
    form = CloseForm(request.POST or None)
    if form.is_valid():
        close_episode(e, request.user, form.cleaned_data["reason"])
        messages.success(request, "Acompanhamento finalizado.")
        return redirect("tracking:detail", pk)
    return render(
        request,
        "tracking/form.html",
        {"form": form, "title": "Finalizar acompanhamento"},
    )


@login_required
@permission_required("tracking.reopen_episode", raise_exception=True)
def reopen(request, pk):
    e = get_object_or_404(
        visible_episodes(request.user), pk=pk, closed_at__isnull=False
    )
    form = CloseForm(request.POST or None)
    if form.is_valid():
        reopen_episode(e, request.user, form.cleaned_data["reason"])
        messages.success(request, "Acompanhamento reaberto.")
        return redirect("tracking:detail", pk)
    return render(
        request, "tracking/form.html", {"form": form, "title": "Reabrir acompanhamento"}
    )


@login_required
@permission_required("tracking.view_update", raise_exception=True)
def photo(request, pk):
    item = get_object_or_404(
        UpdatePhoto.objects.select_related("update"),
        pk=pk,
        update__episode__in=visible_episodes(request.user),
    )
    try:
        stream = item.image.open("rb")
    except (FileNotFoundError, OSError):
        raise Http404("Anexo não encontrado.")
    suffix = item.image.name.rsplit(".", 1)[-1].lower()
    types = {
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "webp": "image/webp",
    }
    return FileResponse(
        stream,
        content_type=types.get(suffix, "application/octet-stream"),
        as_attachment=suffix not in types,
        filename="evidencia." + (suffix if suffix in types else "bin"),
    )

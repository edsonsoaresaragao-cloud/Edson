from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Count, Max, Q, OuterRef, Subquery
from suppliers.models import NPSSnapshot
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from vehicles.models import Supplier
from tracking.models import Episode
from .forms import VisitForm, SupplierOwnerForm
from accounts.access import visible_episodes, visible_suppliers
from .board import supplier_board


@login_required
@permission_required("tracking.view_episode", raise_exception=True)
def board(request):
    return render(
        request, "suppliers/board.html", supplier_board(request.user, request.GET)
    )


@login_required
@permission_required("tracking.view_episode", raise_exception=True)
def supplier_list(request):
    latest = NPSSnapshot.objects.filter(supplier=OuterRef("pk")).order_by(
        "-reference_period"
    )
    qs = (
        visible_suppliers(request.user)
        .annotate(
            active_vehicles=Count(
                "episode",
                filter=Q(
                    episode__closed_at__isnull=True,
                    episode__in=visible_episodes(request.user),
                ),
                distinct=True,
            ),
            last_visit=Max("visits__visited_at"),
            latest_nps=Subquery(latest.values("nps")[:1]),
            latest_nps_responses=Subquery(latest.values("responses")[:1]),
        )
        .select_related("region", "owner")
    )
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(
            Q(display_name__icontains=q)
            | Q(legal_name__icontains=q)
            | Q(tax_id__icontains=q)
            | Q(city__icontains=q)
            | Q(region__code__icontains=q)
        )
    if request.GET.get("region"):
        qs = qs.filter(region_id=request.GET["region"])
    if request.GET.get("owner") == "none":
        qs = qs.filter(owner__isnull=True)
    return render(
        request,
        "suppliers/list.html",
        {"suppliers": qs.order_by("-active_vehicles", "display_name")[:500], "q": q},
    )


@login_required
@permission_required("tracking.view_episode", raise_exception=True)
def detail(request, pk):
    s = get_object_or_404(visible_suppliers(request.user), pk=pk)
    episodes = (
        visible_episodes(request.user)
        .filter(supplier=s, closed_at__isnull=True)
        .select_related("vehicle", "assigned_to", "status")
    )
    return render(
        request,
        "suppliers/detail.html",
        {
            "supplier": s,
            "episodes": episodes,
            "visits": s.visits.all()[:20],
            "nps": s.nps_snapshots.all()[:12],
            "owner_form": SupplierOwnerForm(instance=s),
        },
    )


@login_required
@permission_required("vehicles.change_supplier", raise_exception=True)
def owner_update(request, pk):
    s = get_object_or_404(visible_suppliers(request.user), pk=pk)
    form = SupplierOwnerForm(request.POST, instance=s)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.owner_manual = True
        obj.save()
        messages.success(request, "Responsável do fornecedor atualizado.")
        return redirect("suppliers:detail", pk)
    return redirect("suppliers:detail", pk)


@login_required
@permission_required("suppliers.add_suppliervisit", raise_exception=True)
def visit_create(request):
    form = VisitForm(request.POST or None)
    form.fields["supplier"].queryset = visible_suppliers(request.user).order_by(
        "display_name", "pk"
    )
    if form.is_valid():
        v = form.save(commit=False)
        v.visited_by = request.user
        v.vehicle_count = (
            visible_episodes(request.user)
            .filter(supplier=v.supplier, closed_at__isnull=True)
            .count()
        )
        v.save()
        messages.success(request, "Visita registrada.")
        return redirect("suppliers:detail", v.supplier_id)
    return render(
        request,
        "suppliers/visit_form.html",
        {"form": form, "title": "Registrar visita ao fornecedor"},
    )


@login_required
@permission_required("tracking.view_episode", raise_exception=True)
def nps_list(request):
    qs = (
        visible_suppliers(request.user)
        .annotate(last_nps_period=Max("nps_snapshots__reference_period"))
        .prefetch_related("nps_snapshots")
        .order_by("display_name")
    )
    return render(request, "suppliers/nps.html", {"suppliers": qs})

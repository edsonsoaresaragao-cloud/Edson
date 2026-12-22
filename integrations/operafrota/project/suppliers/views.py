from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.db.models import Max
from suppliers.models import NPSResponse
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from vehicles.models import Supplier
from tracking.models import Episode
from .forms import VisitForm, SupplierOwnerForm
from accounts.access import visible_episodes, visible_suppliers
from .board import supplier_board
from .catalog import catalog_suppliers, search_catalog


@login_required
@permission_required("tracking.view_episode", raise_exception=True)
def board(request):
    return render(
        request, "suppliers/board.html", supplier_board(request.user, request.GET)
    )


@login_required
@permission_required("tracking.view_episode", raise_exception=True)
def supplier_list(request):
    qs = catalog_suppliers(request.user)
    q = request.GET.get("q", "").strip()
    qs = search_catalog(qs, q)
    if request.GET.get("region"):
        region = request.GET["region"]
        qs = (
            qs.filter(region_id=region)
            if region.isascii() and region.isdecimal() and len(region) <= 18
            else qs.none()
        )
    if request.GET.get("owner") == "none":
        qs = qs.filter(owner__isnull=True)
    pending_catalog = qs.filter(nps_catalog__isnull=True).exists()
    page = Paginator(
        qs.order_by("-nps_plates", "nps_catalog__display_name", "tax_id"), 50
    ).get_page(request.GET.get("page"))
    return render(
        request,
        "suppliers/list.html",
        {"suppliers": page, "page": page, "q": q, "pending_catalog": pending_catalog},
    )


@login_required
@permission_required("tracking.view_episode", raise_exception=True)
def detail(request, pk):
    s = get_object_or_404(
        visible_suppliers(request.user).select_related("nps_catalog", "region"), pk=pk
    )
    catalog = getattr(s, "nps_catalog", None)
    from_nps = catalog is not None or NPSResponse.objects.filter(supplier=s).exists()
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
            "supplier_title": (
                catalog.display_name
                if catalog
                else (s.tax_id if from_nps else s.display_name)
            ),
            "supplier_city": catalog.city if catalog else ("" if from_nps else s.city),
            "supplier_district": (
                catalog.district if catalog else ("" if from_nps else s.region)
            ),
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
    form.fields["supplier"].queryset = (
        visible_suppliers(request.user)
        .order_by("display_name", "pk")
        .select_related("nps_catalog")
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

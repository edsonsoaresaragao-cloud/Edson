from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.db.models import Max
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from vehicles.models import Supplier
from vehicles.filtering import FILTER_KEYS, operation_filter_context, parameter_query
from vehicles.technicians import (
    supplier_technician_name,
    with_technician_names,
    with_supplier_technicians,
)
from tracking.models import Episode
from .forms import VisitForm, SupplierOwnerForm
from accounts.access import visible_episodes, visible_suppliers
from .board import supplier_board
from .catalog import catalog_suppliers, search_catalog, supplier_identity
from .evolution import supplier_evolution
from .evolution_forms import EvolutionPeriodForm
from .models import NPSImportBatch


@login_required
@permission_required("tracking.view_episode", raise_exception=True)
def board(request):
    context = supplier_board(request.user, request.GET)
    context.update(
        supplier_board_section=True,
        evolution_query=parameter_query(request.GET, ("regiao",)),
    )
    return render(request, "suppliers/board.html", context)


@login_required
@permission_required("tracking.view_episode", raise_exception=True)
def evolution(request):
    form = EvolutionPeriodForm(request.GET)
    context = {"period_form": form, "supplier_board_section": True}
    if form.is_valid():
        week_start, month_start = form.cleaned_data["semana"], form.cleaned_data["mes"]
        form.data["semana"] = week_start.isoformat()
        context.update(
            supplier_evolution(request.user, request.GET, week_start, month_start)
        )
        rows = context.pop("weekly_rows")
        page = Paginator(rows, 25).get_page(request.GET.get("page"))
        context.update(
            weekly_page=page,
            supplier_count=len(rows),
            report_query=parameter_query(
                {
                    **context["selected_filters"],
                    "semana": week_start.isoformat(),
                    "mes": month_start.strftime("%Y-%m"),
                },
                (*FILTER_KEYS, "semana", "mes"),
            ),
        )
    else:
        context.update(
            operation_filter_context(
                with_technician_names(visible_episodes(request.user)), request.GET
            )
        )
    return render(request, "suppliers/evolution.html", context)


@login_required
@permission_required("tracking.view_episode", raise_exception=True)
def supplier_list(request):
    batch = NPSImportBatch.objects.first()
    qs = catalog_suppliers(request.user, batch)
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
    page = Paginator(
        qs.order_by("-nps_plates", "nps_catalog__display_name", "tax_id"), 50
    ).get_page(request.GET.get("page"))
    for supplier in page.object_list:
        supplier.catalog_identity = supplier_identity(supplier, nps_only=True)
    return render(
        request,
        "suppliers/list.html",
        {"suppliers": page, "page": page, "q": q, "nps_import_batch": batch},
    )


@login_required
@permission_required("tracking.view_episode", raise_exception=True)
def detail(request, pk):
    s = get_object_or_404(
        with_supplier_technicians(visible_suppliers(request.user)).select_related(
            "nps_catalog", "region", "owner"
        ),
        pk=pk,
    )
    identity = supplier_identity(s)
    episodes = (
        visible_episodes(request.user)
        .filter(supplier=s, closed_at__isnull=True)
        .select_related("vehicle", "assigned_to", "status")
        .order_by("vehicle__plate", "service_order", "pk")
    )
    return render(
        request,
        "suppliers/detail.html",
        {
            "supplier": s,
            "supplier_title": identity.display_name,
            "supplier_city": identity.city,
            "supplier_district": identity.district,
            "current_technician_name": supplier_technician_name(s),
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

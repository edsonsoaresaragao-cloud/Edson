import csv
from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import render, redirect
from .forms import VehicleForm
from tracking.models import Episode
from .models import Supplier, Region
from tracking.monitoring import monitoring_state
from accounts.access import visible_episodes


def filtered(request):
    qs = visible_episodes(request.user).select_related(
        "vehicle", "supplier", "supplier__owner", "assigned_to", "status", "region"
    )
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(vehicle__plate__icontains=q) | Q(service_order__icontains=q))
    if request.GET.get("regiao"):
        qs = qs.filter(region_id=request.GET["regiao"])
    segment = request.GET.get("segmento", "").upper()
    if segment in ("GF", "MEOO", "RAC"):
        qs = qs.filter(vehicle__segment=segment)
    supplier = request.GET.get("fornecedor", "").strip()
    if supplier:
        qs = qs.filter(
            Q(supplier__display_name__icontains=supplier)
            | Q(supplier__tax_id__icontains=supplier)
        )
    if request.GET.get("finalizada") != "1":
        qs = qs.filter(closed_at__isnull=True)
    return qs.order_by("-bi_idle_days", "vehicle__plate")


@login_required
@permission_required("tracking.view_episode", raise_exception=True)
def list_episodes(request):
    page = Paginator(filtered(request), 25).get_page(request.GET.get("page"))
    for e in page.object_list:
        e.monitoring_state = monitoring_state(e)
    return render(
        request, "vehicles/list.html", {"page": page, "regions": Region.objects.all()}
    )


@login_required
@permission_required("vehicles.add_vehicle", raise_exception=True)
def vehicle_create(request):
    form = VehicleForm(request.POST or None)
    if form.is_valid():
        form.save()
        return redirect("vehicles:list")
    return render(
        request, "tracking/form.html", {"form": form, "title": "Cadastrar veículo"}
    )


@login_required
@permission_required("tracking.export_episode", raise_exception=True)
def export_csv(request):
    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="monitoramento.csv"'
    resp.write("\ufeff")
    w = csv.writer(resp)
    w.writerow(
        [
            "Placa",
            "SS",
            "Região",
            "Fornecedor",
            "Criticidade",
            "Dias BI",
            "Segmento",
            "Monitoramento",
        ]
    )
    for e in filtered(request):
        w.writerow(
            [
                e.vehicle.plate,
                e.service_order,
                e.region.code,
                e.supplier or "",
                e.operational_criticality,
                e.bi_idle_days,
                e.vehicle.segment,
                monitoring_state(e),
            ]
        )
    return resp

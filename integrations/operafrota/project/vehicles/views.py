import csv
from datetime import datetime, time, timedelta

from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.db.models import Count, OuterRef, Q, Subquery
from django.http import HttpResponse
from django.shortcuts import render, redirect
from django.utils import timezone
from .forms import VehicleForm
from tracking.monitoring import monitoring_state
from tracking.models import Update
from tracking.deliveries import confirmed_deliveries, with_delivery_flags
from accounts.access import visible_episodes
from .technicians import with_technician_names
from .ordering import order_by_supplier
from .filtering import (
    apply_episode_filters,
    operation_filter_context,
    parameter_query,
    search_text,
)
from .segments import segment_label


def monitoring_scope(user, include_closed=False):
    qs = with_technician_names(visible_episodes(user)).select_related(
        "vehicle", "supplier", "supplier__owner", "assigned_to", "status", "region"
    )
    if not include_closed:
        qs = qs.filter(closed_at__isnull=True, bi_present=True)
    return qs


def monitoring_order(params):
    value = params.get("ordem", "").strip()
    value = {
        "responsavel_az": "fornecedor_az",
        "responsavel_za": "fornecedor_za",
    }.get(value, value)
    return value if value in ("fornecedor_az", "fornecedor_za") else ""


def filtered(request, qs=None):
    if qs is None:
        qs = monitoring_scope(request.user, request.GET.get("finalizada") == "1")
    episodes = apply_episode_filters(qs, request.GET)
    order = monitoring_order(request.GET)
    if order:
        return order_by_supplier(episodes, descending=order == "fornecedor_za")
    return episodes.order_by("-bi_idle_days", "vehicle__plate", "service_order", "pk")


def operation_query(params):
    return parameter_query(
        params, ("q", "regiao", "tecnico", "fornecedor", "segmento", "ordem")
    )


def plate_counts(episodes):
    return episodes.aggregate(
        total=Count("vehicle__plate", distinct=True),
        rac=Count("vehicle__plate", filter=Q(vehicle__segment="RAC"), distinct=True),
        gf=Count("vehicle__plate", filter=Q(vehicle__segment="GF"), distinct=True),
        subscription=Count(
            "vehicle__plate", filter=Q(vehicle__segment="MEOO"), distinct=True
        ),
    )


def monitoring_page(episodes, params):
    latest_comment = Update.objects.filter(episode_id=OuterRef("pk")).order_by(
        "-created_at", "-pk"
    )
    episodes = with_delivery_flags(episodes).annotate(
        latest_monitoring_comment=Subquery(latest_comment.values("comment")[:1])
    )
    page = Paginator(episodes, 25).get_page(params.get("page"))
    for e in page.object_list:
        e.monitoring_state = monitoring_state(e)
        if search_text(e.status.name).strip() == "pecas":
            comment = e.latest_monitoring_comment
            description = (
                "Nenhuma atualização registrada."
                if comment is None
                else (comment.strip() or "Última atualização sem descrição.")
            )
            e.parts_history_tooltip = f"Último monitoramento\n{description}"
    return page


@login_required
@permission_required("tracking.view_episode", raise_exception=True)
def list_episodes(request):
    scope = monitoring_scope(request.user, request.GET.get("finalizada") == "1")
    filter_context = operation_filter_context(scope, request.GET)
    episodes = filtered(request, scope)
    counts = plate_counts(episodes) if filter_context["supplier_q"] else None
    return render(
        request,
        "vehicles/list.html",
        {
            "page": monitoring_page(episodes, request.GET),
            "clear_filters_view": "vehicles:list",
            "operation_query": operation_query(request.GET),
            "selected_order": monitoring_order(request.GET),
            "filtered_plate_count": counts["total"] if counts else None,
            "filtered_segment_counts": (
                {
                    "RAC": counts["rac"],
                    "GF": counts["gf"],
                    segment_label("MEOO"): counts["subscription"],
                }
                if counts
                else {}
            ),
            **filter_context,
        },
    )


@login_required
@permission_required("tracking.view_episode", raise_exception=True)
def deliveries_today(request):
    today = timezone.localdate()
    scope = confirmed_deliveries(
        monitoring_scope(request.user, include_closed=True).filter(vehicle__is_deleted=False),
        today,
    )
    episodes = apply_episode_filters(scope, request.GET)
    # Keep the latest authorized confirmation when a plate has several SS.
    first = episodes.filter(vehicle_id=OuterRef("vehicle_id")).order_by(
        "-delivery_confirmed_at", "-pk"
    )
    episodes = episodes.filter(pk=Subquery(first.values("pk")[:1]))
    order = monitoring_order(request.GET)
    episodes = (
        order_by_supplier(episodes, descending=order == "fornecedor_za")
        if order
        else episodes.order_by("-delivery_confirmed_at", "vehicle__plate", "service_order", "pk")
    )
    counts = plate_counts(episodes)
    return render(
        request,
        "vehicles/deliveries.html",
        {
            "page": monitoring_page(episodes, request.GET),
            "delivery_date": today,
            "delivery_counts": counts,
            "delivery_cards": [
                {"key": "total", "label": "Total de placas", "count": counts["total"]},
                {"key": "RAC", "label": "RAC", "count": counts["rac"]},
                {"key": "GF", "label": "GF", "count": counts["gf"]},
                {
                    "key": "ASSINATURA",
                    "label": segment_label("MEOO"),
                    "count": counts["subscription"],
                },
            ],
            "clear_filters_view": "vehicles:deliveries",
            "operation_query": operation_query(request.GET),
            "selected_order": order,
            **operation_filter_context(scope, request.GET),
        },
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
            "Técnico",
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
                e.vehicle.get_segment_display(),
                monitoring_state(e),
                (
                    "'" + e.technician_name
                    if e.technician_name.lstrip().startswith(("=", "+", "-", "@"))
                    else e.technician_name
                ),
            ]
        )
    return resp

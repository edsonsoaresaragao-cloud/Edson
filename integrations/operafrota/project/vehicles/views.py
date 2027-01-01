import csv
from datetime import datetime, time, timedelta

from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.db.models import OuterRef, Subquery
from django.http import HttpResponse
from django.shortcuts import render, redirect
from django.urls import reverse
from django.utils import timezone
from .forms import VehicleForm
from tracking.monitoring import monitoring_state
from tracking.models import Update
from tracking.criticality import CRITICALITY_LABELS, filter_criticality
from tracking.deliveries import confirmed_deliveries, with_delivery_flags
from accounts.access import visible_episodes
from .technicians import with_technician_names
from .ordering import order_by_supplier
from .filtering import (
    apply_episode_filters,
    operation_filter_context,
    parameter_query,
)
from .segments import segment_label
from .metrics import plate_counts, plate_summary_context
from .status_filtering import filter_statuses, status_filter_context


def monitoring_scope(user, include_closed=False):
    qs = (
        with_technician_names(visible_episodes(user))
        .select_related(
            "vehicle", "supplier", "supplier__owner", "assigned_to", "status", "region"
        )
        .filter(vehicle__is_deleted=False)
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
    episodes = filter_statuses(apply_episode_filters(qs, request.GET), request.GET)
    episodes = filter_criticality(episodes, request.GET.get("criticidade", "").strip())
    order = monitoring_order(request.GET)
    if order:
        return order_by_supplier(episodes, descending=order == "fornecedor_za")
    return episodes.order_by("-bi_idle_days", "vehicle__plate", "service_order", "pk")


def operation_query(params):
    return parameter_query(
        params, ("q", "regiao", "tecnico", "fornecedor", "segmento", "ordem", "status")
    )


def csv_text(value):
    text = str(value or "")
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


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
    level = request.GET.get("criticidade", "").strip()
    clear_query = parameter_query(
        request.GET,
        (
            "q",
            "regiao",
            "tecnico",
            "fornecedor",
            "segmento",
            "ordem",
            "finalizada",
            "status",
        ),
    )
    clear_criticality_url = reverse("vehicles:list") + (
        "?" + clear_query if clear_query else ""
    )
    return render(
        request,
        "vehicles/list.html",
        {
            "page": monitoring_page(episodes, request.GET),
            "clear_filters_view": "vehicles:list",
            "operation_query": operation_query(request.GET),
            "selected_order": monitoring_order(request.GET),
            **plate_summary_context(episodes),
            "selected_criticality": level,
            "criticality_label": CRITICALITY_LABELS.get(level, "Indisponível"),
            "clear_criticality_url": clear_criticality_url,
            **status_filter_context(
                scope,
                filter_criticality(apply_episode_filters(scope, request.GET), level),
                request.GET,
                "vehicles:list",
            ),
            **filter_context,
        },
    )


@login_required
@permission_required("tracking.view_episode", raise_exception=True)
def deliveries_today(request):
    today = timezone.localdate()
    scope = confirmed_deliveries(
        monitoring_scope(request.user, include_closed=True).filter(
            vehicle__is_deleted=False
        ),
        today,
    )
    candidates = apply_episode_filters(scope, request.GET)
    episodes = filter_statuses(candidates, request.GET)
    # Keep the latest authorized confirmation when a plate has several SS.
    first = episodes.filter(vehicle_id=OuterRef("vehicle_id")).order_by(
        "-delivery_confirmed_at", "-pk"
    )
    episodes = episodes.filter(pk=Subquery(first.values("pk")[:1]))
    order = monitoring_order(request.GET)
    episodes = (
        order_by_supplier(episodes, descending=order == "fornecedor_za")
        if order
        else episodes.order_by(
            "-delivery_confirmed_at", "vehicle__plate", "service_order", "pk"
        )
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
            **status_filter_context(
                scope, candidates, request.GET, "vehicles:deliveries"
            ),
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
                csv_text(e.service_order),
                csv_text(e.region.code),
                csv_text(e.supplier),
                e.operational_criticality,
                e.bi_idle_days,
                e.vehicle.get_segment_display(),
                monitoring_state(e),
                csv_text(e.technician_name),
            ]
        )
    return resp

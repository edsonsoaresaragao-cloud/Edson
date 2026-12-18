from collections import defaultdict
from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Q, Max
from django.shortcuts import render
from django.utils import timezone
from tracking.models import Episode, DailySnapshot
from tracking.monitoring import monitoring_state
from vehicles.models import Supplier, Region
from suppliers.models import NPSSnapshot, SupplierVisit
from accounts.access import visible_episodes
from vehicles.technicians import with_technician_names, technician_choices


@login_required
@permission_required("tracking.view_episode", raise_exception=True)
def dashboard(request):
    now = timezone.now()
    today = timezone.localdate()
    active = with_technician_names(
        visible_episodes(request.user)
        .filter(closed_at__isnull=True, bi_present=True)
        .select_related("vehicle", "supplier", "supplier__owner", "region")
    )
    technicians = technician_choices(active)
    selected_technician = request.GET.get("tecnico", "").strip()
    active_tab = request.GET.get("tab", "visao")
    if active_tab not in {"visao", "prod", "nps"}:
        active_tab = "visao"
    region_id = request.GET.get("regiao", "")
    supplier_q = request.GET.get("fornecedor", "").strip()
    segment = request.GET.get("segmento", "").upper()
    if region_id:
        active = active.filter(region_id=region_id)
    if selected_technician:
        active = active.filter(technician_name=selected_technician)
    if supplier_q:
        active = active.filter(
            Q(supplier__display_name__icontains=supplier_q)
            | Q(supplier__tax_id__icontains=supplier_q)
        )
    if segment in ("GF", "RAC", "MEOO"):
        active = active.filter(vehicle__segment=segment)
    techs = defaultdict(
        lambda: {
            "portfolio": 0,
            "updated": 0,
            "pending": 0,
            "on_time": 0,
            "overdue": 0,
            "unmonitored": 0,
            "supplier_ids": set(),
        }
    )
    for episode in active.iterator():
        supplier = episode.supplier
        technician = episode.technician_name
        item = techs[technician]
        item["portfolio"] += 1
        if supplier:
            item["supplier_ids"].add(supplier.id)
        if (
            episode.last_update_at
            and timezone.localtime(episode.last_update_at).date() == today
        ):
            item["updated"] += 1
        else:
            item["pending"] += 1
        state = monitoring_state(episode, now)
        if state == "on_time":
            item["on_time"] += 1
        elif state == "overdue":
            item["overdue"] += 1
        else:
            item["unmonitored"] += 1
    thirty_days_ago = today - timezone.timedelta(days=30)
    owners = []
    for name, item in techs.items():
        visits = SupplierVisit.objects.filter(
            supplier_id__in=item["supplier_ids"],
            visited_at__gte=thirty_days_ago,
            visited_at__lte=today,
        ).count()
        owners.append(
            {
                "name": name,
                "portfolio": item["portfolio"],
                "updated": item["updated"],
                "pending": item["pending"],
                "on_time": item["on_time"],
                "overdue_monitoring": item["overdue"],
                "unmonitored": item["unmonitored"],
                "on_time_pct": (
                    round(100 * item["on_time"] / item["portfolio"], 1)
                    if item["portfolio"]
                    else 0
                ),
                "visits_30": visits,
            }
        )
    owners.sort(key=lambda x: (-x["portfolio"], x["name"]))
    supplier_ids = (
        active.exclude(supplier=None).values_list("supplier_id", flat=True).distinct()
    )
    suppliers = Supplier.objects.filter(id__in=supplier_ids).annotate(
        last_visit=Max("visits__visited_at")
    )
    visited = suppliers.filter(last_visit__gte=thirty_days_ago).count()
    pending_visits = suppliers.filter(
        Q(last_visit__lt=thirty_days_ago) | Q(last_visit=None)
    ).count()
    snapshots = DailySnapshot.objects.all()
    if segment in ("GF", "RAC", "MEOO"):
        snapshots = snapshots.filter(segment=segment)
    latest_dates = list(
        snapshots.order_by()
        .values_list("snapshot_date", flat=True)
        .distinct()
        .order_by("-snapshot_date")[:2]
    )

    def snapshot_total(date, field):
        return (
            sum(getattr(s, field) for s in snapshots.filter(snapshot_date=date))
            if date
            else 0
        )

    latest = latest_dates[0] if latest_dates else None
    prev = latest_dates[1] if len(latest_dates) > 1 else None
    # Historical snapshots have segment totals, without technician/region attribution.
    nps_rows = list(
        NPSSnapshot.objects.filter(supplier_id__in=supplier_ids)
        .values(
            "supplier__display_name",
            "supplier__region__code",
            "nps",
            "responses",
            "reference_period",
        )
        .order_by("-responses", "supplier__display_name")[:500]
    )
    can_global = request.user.has_perm("tracking.view_all_episodes")
    has_portfolio_filters = bool(region_id or supplier_q or selected_technician)
    show_history = can_global and not has_portfolio_filters
    return render(
        request,
        "dashboards/dashboard.html",
        {
            "total": active.count(),
            "new": (
                snapshot_total(latest, "entries") if show_history and latest else None
            ),
            "finished": (
                snapshot_total(latest, "exits") if show_history and latest else None
            ),
            "previous_stock": (
                snapshot_total(prev, "stock") if show_history and prev else None
            ),
            "net": (
                snapshot_total(latest, "stock") - snapshot_total(prev, "stock")
                if show_history and prev
                else None
            ),
            "overdue": active.filter(expected_at__lt=now).count(),
            "grave": active.filter(bi_idle_days__gte=60).count(),
            "alta": active.filter(bi_idle_days__gte=30, bi_idle_days__lt=60).count(),
            "media": active.filter(bi_idle_days__gte=20, bi_idle_days__lt=30).count(),
            "baixa": active.filter(bi_idle_days__lt=20).count(),
            "by_owner": owners,
            "visited": visited,
            "pending_visits": pending_visits,
            "coverage": (
                round(100 * visited / (visited + pending_visits), 1)
                if visited + pending_visits
                else 0
            ),
            "visit_days": 30,
            "nps_rows": nps_rows,
            "regions": Region.objects.all(),
            "selected_region": region_id,
            "supplier_q": supplier_q,
            "selected_segment": segment,
            "technicians": technicians,
            "selected_technician": selected_technician,
            "technician_unavailable": bool(
                selected_technician and selected_technician not in technicians
            ),
            "active_tab": active_tab,
            "history_filtered": can_global and has_portfolio_filters,
        },
    )

from collections import defaultdict
from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Q, Max
from django.shortcuts import render
from django.utils import timezone
from tracking.monitoring import monitoring_state
from vehicles.models import Supplier
from suppliers.models import NPSSnapshot, SupplierVisit
from accounts.access import visible_episodes
from vehicles.technicians import with_technician_names
from vehicles.filtering import apply_episode_filters, operation_filter_context
from .history import filtered_plate_history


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
    filter_context = operation_filter_context(active, request.GET)
    active_tab = request.GET.get("tab", "visao")
    if active_tab not in {"visao", "prod", "nps"}:
        active_tab = "visao"
    active = apply_episode_filters(active, request.GET, include_search=False)
    current_plates = set(active.values_list("vehicle__plate", flat=True))
    history = filtered_plate_history(request.user, request.GET, current_plates)
    plate_severity = (
        active.order_by().values("vehicle_id").annotate(idle_days=Max("bi_idle_days"))
    )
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
    return render(
        request,
        "dashboards/dashboard.html",
        {
            "total": len(current_plates),
            **history,
            "overdue": active.filter(expected_at__lt=now)
            .values("vehicle_id")
            .distinct()
            .count(),
            "grave": plate_severity.filter(idle_days__gte=60).count(),
            "alta": plate_severity.filter(idle_days__gte=30, idle_days__lt=60).count(),
            "media": plate_severity.filter(idle_days__gte=20, idle_days__lt=30).count(),
            "baixa": plate_severity.filter(idle_days__lt=20).count(),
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
            **filter_context,
            "active_tab": active_tab,
        },
    )

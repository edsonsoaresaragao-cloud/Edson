from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Q, Max
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from vehicles.models import Supplier
from accounts.access import visible_episodes
from vehicles.technicians import with_technician_names
from vehicles.filtering import (
    FILTER_KEYS,
    apply_episode_filters,
    operation_filter_context,
    parameter_query,
)
from vehicles.metrics import plate_summary_context
from tracking.criticality import CRITICALITY_LABELS, criticality_counts
from .history import filtered_plate_history
from .productivity import technician_productivity
from .nps import nps_context


@login_required
@permission_required("tracking.view_episode", raise_exception=True)
def dashboard(request):
    now = timezone.now()
    today = timezone.localdate()
    active = with_technician_names(
        visible_episodes(request.user)
        .filter(closed_at__isnull=True, bi_present=True, vehicle__is_deleted=False)
        .select_related("vehicle", "supplier", "supplier__owner", "region")
    )
    filter_context = operation_filter_context(active, request.GET)
    active_tab = request.GET.get("tab", "visao")
    if active_tab not in {"visao", "prod", "nps"}:
        active_tab = "visao"
    active = apply_episode_filters(active, request.GET, include_search=False)
    current_plates = set(active.values_list("vehicle__plate", flat=True))
    history = filtered_plate_history(request.user, request.GET, current_plates)
    severity = criticality_counts(active)
    criticality_urls = {
        level: reverse("vehicles:list")
        + "?"
        + parameter_query(
            {**filter_context["selected_filters"], "criticidade": level},
            (*FILTER_KEYS, "criticidade"),
        )
        for level in CRITICALITY_LABELS
    }
    owners = technician_productivity(active, now)
    thirty_days_ago = today - timezone.timedelta(days=30)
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
    nps = nps_context(active, request.GET, today)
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
            "grave": severity["severe"],
            "alta": severity["high"],
            "media": severity["medium"],
            "baixa": severity["low"],
            "criticality_urls": criticality_urls,
            **plate_summary_context(active),
            "by_owner": owners,
            "visited": visited,
            "pending_visits": pending_visits,
            "coverage": (
                round(100 * visited / (visited + pending_visits), 1)
                if visited + pending_visits
                else 0
            ),
            "visit_days": 30,
            **nps,
            **filter_context,
            "active_tab": active_tab,
        },
    )

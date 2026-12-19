"""Per-technician plate counts and supplier portfolios in the filtered scope."""

from collections import Counter, defaultdict

from django.db.models import Count
from django.utils import timezone

from suppliers.models import SupplierVisit
from tracking.monitoring import monitoring_state


def technician_productivity(episodes, now):
    today = timezone.localtime(now).date()
    groups = defaultdict(
        lambda: {"plates": set(), "updated": set(), "states": {}, "suppliers": set()}
    )
    priority = {"on_time": 0, "unmonitored": 1, "overdue": 2}
    for episode in episodes.iterator():
        group = groups[episode.technician_name]
        plate = episode.vehicle_id
        group["plates"].add(plate)
        if episode.supplier_id:
            group["suppliers"].add(episode.supplier_id)
        if (
            episode.last_update_at
            and timezone.localtime(episode.last_update_at).date() == today
        ):
            group["updated"].add(plate)
        # A plate is on time only when every SS in this scope is on time.
        # An overdue SS takes precedence over an unmonitored or on-time SS.
        state = monitoring_state(episode, now)
        previous = group["states"].get(plate)
        if previous is None or priority[state] > priority[previous]:
            group["states"][plate] = state
    supplier_ids = set().union(*(group["suppliers"] for group in groups.values()))
    visits = dict(
        SupplierVisit.objects.filter(
            supplier_id__in=supplier_ids,
            visited_at__gte=today - timezone.timedelta(days=30),
            visited_at__lte=today,
        )
        .order_by()
        .values("supplier_id")
        .annotate(total=Count("pk"))
        .values_list("supplier_id", "total")
    )
    rows = []
    for name, group in groups.items():
        states = Counter(group["states"].values())
        rows.append(
            {
                "name": name,
                "plates": len(group["plates"]),
                "updated": len(group["updated"]),
                "pending": len(group["plates"] - group["updated"]),
                "on_time": states["on_time"],
                "overdue_monitoring": states["overdue"],
                "portfolio": len(group["suppliers"]),
                "visits_30": sum(visits.get(pk, 0) for pk in group["suppliers"]),
            }
        )
    return sorted(rows, key=lambda row: (-row["plates"], row["name"]))

"""Plate criticality uses the highest idle time in the authorized, filtered scope."""

from django.db.models import Max

from .models import Episode

CRITICALITY_LABELS = dict(Episode.Severity.choices)
LIMITS = {
    Episode.Severity.LOW: (None, 20),
    Episode.Severity.MEDIUM: (20, 30),
    Episode.Severity.HIGH: (30, 60),
    Episode.Severity.SEVERE: (60, None),
}


def in_band(episodes, level, field):
    if level not in LIMITS:
        return episodes.none()
    lower, upper = LIMITS[level]
    bounds = {}
    if lower is not None:
        bounds[field + "__gte"] = lower
    if upper is not None:
        bounds[field + "__lt"] = upper
    return episodes.filter(**bounds)


def plate_criticalities(episodes):
    return (
        episodes.order_by().values("vehicle_id").annotate(idle_days=Max("bi_idle_days"))
    )


def criticality_counts(episodes):
    plates = plate_criticalities(episodes)
    return {level: in_band(plates, level, "idle_days").count() for level in LIMITS}


def filter_criticality(episodes, level):
    if not level:
        return episodes
    plates = in_band(plate_criticalities(episodes), level, "idle_days").values(
        "vehicle_id"
    )
    # Keep the card's unique plate membership and show only SS in that band.
    # A younger SS must not put the same plate back into a lower-risk card.
    return in_band(episodes.filter(vehicle_id__in=plates), level, "bi_idle_days")

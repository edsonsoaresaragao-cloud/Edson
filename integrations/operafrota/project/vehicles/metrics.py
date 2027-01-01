"""Unique plate totals shared by dashboard, monitoring and deliveries."""

from django.db.models import Count, Q

from .segments import segment_label


def plate_counts(episodes):
    return episodes.aggregate(
        total=Count("vehicle__plate", distinct=True),
        rac=Count("vehicle__plate", filter=Q(vehicle__segment="RAC"), distinct=True),
        gf=Count("vehicle__plate", filter=Q(vehicle__segment="GF"), distinct=True),
        subscription=Count(
            "vehicle__plate", filter=Q(vehicle__segment="MEOO"), distinct=True
        ),
    )


def plate_summary_context(episodes):
    counts = plate_counts(episodes)
    return {
        "filtered_plate_count": counts["total"],
        "filtered_segment_counts": {
            "RAC": counts["rac"],
            "GF": counts["gf"],
            segment_label("MEOO"): counts["subscription"],
        },
    }

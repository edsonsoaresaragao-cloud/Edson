"""Monitoring order using the supplier name displayed in the table."""

from django.db.models import Case, IntegerField, Value, When

from .filtering import search_text


def order_by_supplier(episodes, descending=False):
    names = sorted(
        episodes.filter(supplier__isnull=False)
        .order_by()
        .values_list("supplier__display_name", flat=True)
        .distinct(),
        key=lambda name: (search_text(name), name.casefold(), name),
        reverse=descending,
    )
    # Rank only authorized, filtered names; keep missing suppliers last in both orders.
    return episodes.annotate(
        supplier_order=Case(
            *(
                When(supplier__display_name=name, then=Value(rank))
                for rank, name in enumerate(names)
            ),
            default=Value(len(names)),
            output_field=IntegerField(),
        )
    ).order_by(
        "supplier_order", "-bi_idle_days", "vehicle__plate", "service_order", "pk"
    )

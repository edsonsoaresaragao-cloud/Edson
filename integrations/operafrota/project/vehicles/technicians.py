"""Technicians are the workshop owners shown in monitoring and productivity."""

from django.db.models import Case, CharField, F, IntegerField, Value, When
from django.db.models.functions import Coalesce, Concat, NullIf, Trim
from .filtering import search_text

UNASSIGNED_TECHNICIAN = "Sem responsável"


def with_technician_names(episodes):
    full_name = Trim(
        Concat(
            "supplier__owner__first_name",
            Value(" "),
            "supplier__owner__last_name",
            output_field=CharField(),
        )
    )
    registered_name = Coalesce(
        NullIf(full_name, Value("")),
        F("supplier__owner__username"),
        output_field=CharField(),
    )
    imported_name = Coalesce(
        NullIf(Trim(F("supplier__owner_source_name")), Value("")),
        Value(UNASSIGNED_TECHNICIAN),
        output_field=CharField(),
    )
    return episodes.annotate(
        technician_name=Case(
            When(supplier__owner__isnull=False, then=registered_name),
            default=imported_name,
            output_field=CharField(),
        )
    )


def technician_choices(episodes):
    # Call only on an already authorized queryset, before applying the selected name.
    names = (
        episodes.order_by("technician_name")
        .values_list("technician_name", flat=True)
        .distinct()
    )
    return sorted(names, key=lambda name: (name.casefold(), name))


def order_by_technician(episodes, descending=False):
    names = sorted(
        episodes.order_by().values_list("technician_name", flat=True).distinct(),
        key=lambda name: (search_text(name), name.casefold(), name),
        reverse=descending,
    )
    # Rank only authorized, filtered names. Fold accents consistently across databases.
    return episodes.annotate(
        technician_order=Case(
            *(
                When(technician_name=name, then=Value(rank))
                for rank, name in enumerate(names)
            ),
            default=Value(len(names)),
            output_field=IntegerField(),
        )
    ).order_by(
        "technician_order", "-bi_idle_days", "vehicle__plate", "service_order", "pk"
    )

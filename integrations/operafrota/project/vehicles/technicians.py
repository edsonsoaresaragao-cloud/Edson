"""Technicians are the workshop owners shown in monitoring and productivity."""

from django.db.models import Case, CharField, F, Value, When
from django.db.models.functions import Coalesce, Concat, NullIf, Trim

UNASSIGNED_TECHNICIAN = "Sem responsável"


def supplier_technician_name(supplier):
    """Use the current supplier owner, matching monitoring's display priority."""
    if supplier.owner_id:
        return supplier.owner.get_full_name().strip() or supplier.owner.get_username()
    return supplier.owner_source_name.strip() or UNASSIGNED_TECHNICIAN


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

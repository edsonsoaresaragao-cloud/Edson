"""One confirmed technician by CNPJ, inherited without changing access portfolios."""

from django.db.models import Case, CharField, F, OuterRef, Subquery, Value, When
from django.db.models.functions import Coalesce, Concat, NullIf, Trim
from suppliers.models import SupplierTechnicianReference
from .tax_ids import unmasked_tax_expression

UNASSIGNED_TECHNICIAN = "Sem responsável"


def _confirmed_name(tax_field):
    tax = unmasked_tax_expression(OuterRef(tax_field))
    return Subquery(
        SupplierTechnicianReference.objects.filter(tax_id=tax, technician__isnull=False)
        .order_by()
        .values("technician__name")[:1],
        output_field=CharField(),
    )


def with_supplier_technicians(suppliers):
    return suppliers.annotate(
        confirmed_technician_name=_confirmed_name("tax_id"),
        imported_technician_name=_daily_name(""),
    )


def _daily_name(prefix):
    return Case(
        When(
            **{
                f"{prefix}import_source__import_job__state": "done",
                f"{prefix}import_source__import_job__confirmed_at__isnull": False,
            },
            then=NullIf(Trim(F(f"{prefix}import_source__technician_name")), Value("")),
        ),
        default=Value(None),
        output_field=CharField(),
    )


def daily_supplier_technician(supplier):
    if hasattr(supplier, "imported_technician_name"):
        return supplier.imported_technician_name or ""
    source = getattr(supplier, "import_source", None)
    if source and source.import_job.state == "done" and source.import_job.confirmed_at:
        return source.technician_name
    return ""


def confirmed_supplier_technician(supplier):
    if hasattr(supplier, "confirmed_technician_name"):
        return supplier.confirmed_technician_name or ""
    from .filtering import complete_tax_id

    tax = complete_tax_id(supplier.tax_id)
    if not tax or not int(tax):
        return ""
    return (
        SupplierTechnicianReference.objects.filter(tax_id=tax, technician__isnull=False)
        .values_list("technician__name", flat=True)
        .first()
        or ""
    )


def supplier_technician_name(supplier):
    name = confirmed_supplier_technician(supplier)
    if name:
        return name
    if supplier.owner_id:
        return supplier.owner.get_full_name().strip() or supplier.owner.get_username()
    return (
        supplier.owner_source_name.strip()
        or daily_supplier_technician(supplier)
        or UNASSIGNED_TECHNICIAN
    )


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
        _daily_name("supplier__"),
        Value(UNASSIGNED_TECHNICIAN),
        output_field=CharField(),
    )
    return episodes.annotate(
        technician_name=Coalesce(
            _confirmed_name("supplier__tax_id"),
            Case(
                When(supplier__owner__isnull=False, then=registered_name),
                default=imported_name,
                output_field=CharField(),
            ),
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

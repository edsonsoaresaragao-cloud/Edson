"""Supplier identity sourced exclusively from imported NPS workbooks."""

import re

from django.core.exceptions import ValidationError
from django.db.models import Count, Exists, IntegerField, Max, OuterRef, Subquery, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from accounts.access import visible_suppliers
from vehicles.filtering import search_text
from vehicles.validators import normalize_plate
from .models import NPSResponse, NPSSnapshot, SupplierNPSCatalog

FIELDS = {
    "display_name": (("fornecedor",), 180),
    "city": (("cidade", "municipio"), 100),
    "state": (("uf", "estado"), 2),
    "district": (("distrito", "distrital", "regiao", "regional"), 80),
    "owner_name": (
        ("responsaveldaoficina", "responsavelfornecedor", "responsavel", "tecnico"),
        150,
    ),
}


def catalog_columns(index):
    normalized = {
        re.sub(r"[^a-z0-9]", "", search_text(str(header))): position
        for header, position in index.items()
    }
    return {
        field: next(
            (normalized[alias] for alias in aliases if alias in normalized), None
        )
        for field, (aliases, _) in FIELDS.items()
    }


def catalog_values(row, columns):
    values = {}
    for field, position in columns.items():
        if position is None:
            continue
        value = row[position] if position < len(row) else ""
        text = str(value or "").strip()
        values[field] = (text.upper() if field == "state" else text)[: FIELDS[field][1]]
    return values


def normalized_nps_plate(value):
    try:
        return normalize_plate(str(value or ""))
    except ValidationError:
        return ""


def save_catalog(records, source_name):
    imported_at = timezone.now()
    for supplier_id, (_, values) in records.items():
        # Missing optional columns keep earlier NPS values, never network/BI values.
        SupplierNPSCatalog.objects.update_or_create(
            supplier_id=supplier_id,
            defaults={
                **values,
                "source_name": source_name[:255],
                "imported_at": imported_at,
            },
        )


def supplier_choice_name(supplier):
    catalog = getattr(supplier, "nps_catalog", None)
    return catalog.display_name if catalog else str(supplier)


def catalog_suppliers(user):
    responses = NPSResponse.objects.filter(supplier_id=OuterRef("pk"))
    plates = (
        responses.exclude(normalized_plate="")
        .order_by()
        .values("supplier_id")
        .annotate(total=Count("normalized_plate", distinct=True))
        .values("total")[:1]
    )
    latest = NPSSnapshot.objects.filter(supplier_id=OuterRef("pk")).order_by(
        "-reference_period"
    )
    return (
        visible_suppliers(user)
        .filter(Exists(responses))
        .annotate(
            nps_plates=Coalesce(
                Subquery(plates), Value(0), output_field=IntegerField()
            ),
            last_visit=Max("visits__visited_at"),
            latest_nps=Subquery(latest.values("nps")[:1]),
            latest_nps_responses=Subquery(latest.values("responses")[:1]),
        )
        .select_related("nps_catalog")
    )


def search_catalog(suppliers, query):
    if not query:
        return suppliers
    folded = search_text(query)
    digits = re.sub(r"\D", "", query) if re.fullmatch(r"[0-9./\s-]+", query) else ""
    records = suppliers.order_by().values_list(
        "pk",
        "tax_id",
        "nps_catalog__display_name",
        "nps_catalog__city",
        "nps_catalog__state",
        "nps_catalog__district",
        "nps_catalog__owner_name",
    )
    matching = [
        pk
        for pk, tax_id, *values in records.iterator()
        if (digits and digits in tax_id)
        or any(folded in search_text(value or "") for value in [tax_id, *values])
    ]
    return suppliers.filter(pk__in=matching)

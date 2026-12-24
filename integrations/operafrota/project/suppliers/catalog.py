"""NPS suppliers, supplemented by their existing registration when fields are missing."""

import re
from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.db.models import Count, Exists, IntegerField, Max, OuterRef, Subquery, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from accounts.access import visible_suppliers
from vehicles.filtering import complete_tax_id, search_text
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


def _text(value):
    text = str(value or "").strip()
    return "" if text == "-" else text


def supplier_choice_name(supplier):
    catalog = getattr(supplier, "nps_catalog", None)
    for value in (
        catalog.display_name if catalog else "",
        supplier.display_name,
        supplier.legal_name,
    ):
        name = _text(value)
        if name and complete_tax_id(name) != supplier.tax_id:
            return name
    return supplier.tax_id


@dataclass(frozen=True)
class SupplierIdentity:
    display_name: str
    city: str
    state: str
    district: str
    owner_name: str


def supplier_identity(supplier):
    catalog = getattr(supplier, "nps_catalog", None)
    district = _text(catalog.district) if catalog else ""
    if search_text(district).replace("-", "") == "semdistrito":
        district = ""
    if not district and supplier.region:
        district = _text(supplier.region.code)
        if search_text(district).replace("-", "") == "semdistrito":
            district = ""

    owner_name = _text(catalog.owner_name) if catalog else ""
    if not owner_name:
        if supplier.owner:
            owner_name = (
                _text(supplier.owner.get_full_name()) or supplier.owner.username
            )
        else:
            owner_name = _text(supplier.owner_source_name)

    # Keep city/UF from the same source instead of combining different locations.
    if catalog and (_text(catalog.city) or _text(catalog.state)):
        city, state = _text(catalog.city), _text(catalog.state)
    else:
        city, state = _text(supplier.city), _text(supplier.state)

    return SupplierIdentity(
        display_name=supplier_choice_name(supplier),
        city=city,
        state=state,
        district=district,
        owner_name=owner_name,
    )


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
        .select_related("nps_catalog", "region", "owner")
    )


def search_catalog(suppliers, query):
    if not query:
        return suppliers
    folded = search_text(query)
    digits = re.sub(r"\D", "", query) if re.fullmatch(r"[0-9./\s-]+", query) else ""
    matching = []
    for supplier in suppliers.order_by().iterator(chunk_size=500):
        identity = supplier_identity(supplier)
        values = (
            supplier.tax_id,
            identity.display_name,
            identity.city,
            identity.state,
            identity.district,
            identity.owner_name,
        )
        if (digits and digits in supplier.tax_id) or any(
            folded in search_text(value) for value in values
        ):
            matching.append(supplier.pk)
    return suppliers.filter(pk__in=matching)

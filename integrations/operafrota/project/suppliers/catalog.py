"""Latest-file NPS list and identities used by existing supplier details."""

import re
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.db.models import F, Max

from accounts.access import visible_suppliers
from vehicles.filtering import complete_tax_id, search_text
from vehicles.validators import normalize_plate
from vehicles.technicians import (
    confirmed_supplier_technician,
    with_supplier_technicians,
    daily_supplier_technician,
)
from .models import SupplierNPSCatalog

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


def save_catalog(records, batch):
    # Use the workbook membership, including responses already saved by older uploads.
    plates = {}
    periods = {}
    for supplier_id, plate, response_date, score in (
        batch.responses.order_by()
        .values_list("supplier_id", "normalized_plate", "response_date", "score")
        .iterator(chunk_size=1000)
    ):
        if plate:
            plates.setdefault(supplier_id, set()).add(plate)
        month = response_date.replace(day=1)
        monthly = periods.setdefault(supplier_id, {})
        counts = monthly.setdefault(month, [0, 0, 0])
        counts[0] += 1
        counts[1] += int(score >= 9)
        counts[2] += int(score <= 6)

    for supplier_id, (_, values) in records.items():
        month = max(periods[supplier_id])
        total, promoters, detractors = periods[supplier_id][month]
        nps = (Decimal(promoters - detractors) * 100 / Decimal(total)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        SupplierNPSCatalog.objects.update_or_create(
            supplier_id=supplier_id,
            defaults={
                # A missing column belongs to this file too: do not retain old values.
                **dict.fromkeys(FIELDS, ""),
                **values,
                "source_name": batch.source_name,
                "imported_at": batch.imported_at,
                "import_batch": batch,
                "plate_count": len(plates.get(supplier_id, ())),
                "latest_reference_period": month,
                "latest_nps": nps,
                "latest_nps_responses": total,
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


def supplier_identity(supplier, *, nps_only=False):
    catalog = getattr(supplier, "nps_catalog", None)
    confirmed = confirmed_supplier_technician(supplier)
    if nps_only:
        name = _text(catalog.display_name) if catalog else ""
        if not name or complete_tax_id(name) == supplier.tax_id:
            name = supplier.tax_id
        return SupplierIdentity(
            display_name=name,
            city=_text(catalog.city) if catalog else "",
            state=_text(catalog.state) if catalog else "",
            district=_text(catalog.district) if catalog else "",
            owner_name=confirmed
            or (_text(catalog.owner_name) if catalog else "")
            or daily_supplier_technician(supplier),
        )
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
        owner_name=confirmed or owner_name or daily_supplier_technician(supplier),
    )


def catalog_suppliers(user, batch):
    suppliers = (
        with_supplier_technicians(visible_suppliers(user))
        .annotate(
            nps_plates=F("nps_catalog__plate_count"),
            last_visit=Max("visits__visited_at"),
            latest_nps=F("nps_catalog__latest_nps"),
            latest_nps_responses=F("nps_catalog__latest_nps_responses"),
        )
        .select_related("nps_catalog", "region", "owner")
    )
    return (
        suppliers.filter(nps_catalog__import_batch=batch) if batch else suppliers.none()
    )


def search_catalog(suppliers, query):
    if not query:
        return suppliers
    folded = search_text(query)
    digits = re.sub(r"\D", "", query) if re.fullmatch(r"[0-9./\s-]+", query) else ""
    matching = []
    for supplier in suppliers.order_by().iterator(chunk_size=500):
        identity = supplier_identity(supplier, nps_only=True)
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

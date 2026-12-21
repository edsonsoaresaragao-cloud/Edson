"""Shared query rules and authorized relationships for the operation filters."""

import re
import unicodedata

from django.db.models import Q
from .segments import normalize_segment, segment_label

FILTER_KEYS = ("regiao", "tecnico", "fornecedor", "segmento")
SEGMENTS = {"GF": "Gestão de Frotas", "RAC": "Locação diária", "MEOO": "Assinatura"}


def search_text(value):
    return "".join(
        char
        for char in unicodedata.normalize("NFKD", value)
        if not unicodedata.combining(char)
    ).lower()


def filter_values(params):
    values = {key: params.get(key, "").strip() for key in FILTER_KEYS}
    values["segmento"] = normalize_segment(values["segmento"])
    region = values["regiao"]
    if region.isascii() and region.isdecimal() and len(region) <= 19:
        values["regiao"] = str(int(region))
    return values


def complete_tax_id(value):
    if re.fullmatch(r"[0-9./\s-]+", value):
        digits = re.sub(r"\D", "", value)
        if len(digits) == 14:
            return digits
    return None


def apply_episode_filters(episodes, params, include_search=True):
    values = filter_values(params)
    segment = values["segmento"]
    if segment:
        if segment not in SEGMENTS:
            return episodes.none()
        episodes = episodes.filter(vehicle__segment=segment)
    region = values["regiao"]
    if region:
        if (
            not region.isascii()
            or not region.isdecimal()
            or len(region) > 19
            or int(region) > 2**63 - 1
        ):
            return episodes.none()
        episodes = episodes.filter(region_id=int(region))
    if values["tecnico"]:
        episodes = episodes.filter(technician_name=values["tecnico"])
    supplier = values["fornecedor"]
    if supplier:
        tax_id = complete_tax_id(supplier)
        if tax_id:
            episodes = episodes.filter(supplier__tax_id=tax_id)
        else:
            # Portable accent-insensitive matching, scoped to authorized episodes.
            # Completed CNPJ selections use the indexed equality path above.
            query = search_text(supplier)
            names = (
                episodes.order_by()
                .exclude(supplier=None)
                .values_list(
                    "supplier_id", "supplier__display_name", "supplier__tax_id"
                )
                .distinct()
            )
            matches = [
                pk
                for pk, name, tax in names.iterator()
                if query in search_text(name) or query in search_text(tax)
            ]
            episodes = episodes.filter(supplier_id__in=matches)
    query = params.get("q", "").strip() if include_search else ""
    if query:
        episodes = episodes.filter(
            Q(vehicle__plate__icontains=query) | Q(service_order__icontains=query)
        )
    return episodes


def format_tax_id(value):
    return (
        f"{value[:2]}.{value[2:5]}.{value[5:8]}/{value[8:12]}-{value[12:]}"
        if len(value) == 14
        else value
    )


def build_filter_data(authorized_episodes, selected):
    fields = {key: {} for key in FILTER_KEYS}
    links = []
    rows = (
        authorized_episodes.order_by()
        .values(
            "region_id",
            "region__code",
            "region__name",
            "technician_name",
            "supplier__tax_id",
            "supplier__display_name",
            "vehicle__segment",
        )
        .distinct()
    )
    for row in rows.iterator():
        region = str(row["region_id"])
        technician = row["technician_name"]
        supplier = row["supplier__tax_id"] or ""
        segment = row["vehicle__segment"]
        fields["regiao"][region] = {
            "value": region,
            "text": row["region__code"],
            "search": row["region__name"],
        }
        fields["tecnico"][technician] = {"value": technician, "text": technician}
        if supplier:
            fields["fornecedor"][supplier] = {
                "value": supplier,
                "text": row["supplier__display_name"],
                "tax": format_tax_id(supplier),
                "search": supplier,
            }
        if segment in SEGMENTS:
            fields["segmento"][segment] = {
                "value": segment,
                "text": segment_label(segment),
                "search": f"{SEGMENTS[segment]} {segment}",
            }
        links.append([region, technician, supplier, segment])
    return {
        "fields": {
            key: sorted(
                items.values(),
                key=lambda item: (item["text"].casefold(), item["value"]),
            )
            for key, items in fields.items()
        },
        "links": links,
        "selected": selected,
    }


def compatible_options(data, selected, field):
    parents = {
        "regiao": ("segmento",),
        "tecnico": ("regiao", "segmento"),
        "fornecedor": ("regiao", "tecnico", "segmento"),
        "segmento": (),
    }
    allowed = set()
    for row in data["links"]:
        if all(
            not selected[parent] or selected[parent] == row[FILTER_KEYS.index(parent)]
            for parent in parents[field]
        ):
            allowed.add(row[FILTER_KEYS.index(field)])
    return [item for item in data["fields"][field] if item["value"] in allowed]


def operation_filter_context(authorized_episodes, params):
    selected = filter_values(params)
    data = build_filter_data(authorized_episodes, selected)
    options = {key: compatible_options(data, selected, key) for key in FILTER_KEYS}
    return {
        "filter_data": data,
        "regions": options["regiao"],
        "technicians": [item["value"] for item in options["tecnico"]],
        "segments": options["segmento"],
        "selected_region": selected["regiao"],
        "selected_technician": selected["tecnico"],
        "supplier_q": selected["fornecedor"],
        "selected_segment": selected["segmento"],
        "region_unavailable": bool(
            selected["regiao"]
            and not any(
                item["value"] == selected["regiao"] for item in options["regiao"]
            )
        ),
        "technician_unavailable": bool(
            selected["tecnico"]
            and not any(
                item["value"] == selected["tecnico"] for item in options["tecnico"]
            )
        ),
        "segment_unavailable": bool(
            selected["segmento"]
            and not any(
                item["value"] == selected["segmento"] for item in options["segmento"]
            )
        ),
    }

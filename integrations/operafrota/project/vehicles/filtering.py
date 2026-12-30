"""Shared query rules and authorized relationships for the operation filters."""

import re
import unicodedata
from urllib.parse import urlencode

from django.db.models import F, Q
from .segments import normalize_segment, segment_label
from .tax_ids import unmasked_tax_expression

FILTER_KEYS = ("regiao", "tecnico", "fornecedor", "segmento")
SEGMENTS = {"GF": "Gestão de Frotas", "RAC": "Locação diária", "MEOO": "Assinatura"}


def search_text(value):
    return "".join(
        char
        for char in unicodedata.normalize("NFKD", value)
        if not unicodedata.combining(char)
    ).lower()


def filter_values(params):
    values = {key: (parameter_values(params, key) or [""])[-1] for key in FILTER_KEYS}
    values["segmento"] = normalize_segment(values["segmento"])
    region = values["regiao"]
    if region.isascii() and region.isdecimal() and len(region) <= 19:
        values["regiao"] = str(int(region))
    return values


def parameter_values(params, key):
    raw = params.getlist(key) if hasattr(params, "getlist") else params.get(key, [])
    if not isinstance(raw, (list, tuple)):
        raw = [raw]
    return [
        str(value).strip() for value in raw if value is not None and str(value).strip()
    ]


def filter_selections(params):
    selected = {}
    for key in FILTER_KEYS:
        values = parameter_values(params, key)
        if key == "segmento":
            values = [normalize_segment(value) for value in values]
        elif key == "regiao":
            values = [
                (
                    str(int(value))
                    if value.isascii() and value.isdecimal() and len(value) <= 19
                    else value
                )
                for value in values
            ]
        elif key == "fornecedor":
            values = [complete_tax_id(value) or value for value in values]
        selected[key] = list(dict.fromkeys(values))
    return selected


def parameter_query(params, keys):
    return urlencode(
        [(key, value) for key in keys for value in parameter_values(params, key)]
    )


def complete_tax_id(value):
    if re.fullmatch(r"[0-9./\s-]+", value):
        digits = re.sub(r"\D", "", value)
        if len(digits) == 14:
            return digits
    return None


def apply_episode_filters(episodes, params, include_search=True):
    values = filter_selections(params)
    if values["segmento"]:
        episodes = episodes.filter(vehicle__segment__in=values["segmento"])
    if values["regiao"]:
        regions = [
            int(value)
            for value in values["regiao"]
            if value.isascii()
            and value.isdecimal()
            and len(value) <= 19
            and int(value) <= 2**63 - 1
        ]
        episodes = episodes.filter(region_id__in=regions)
    if values["tecnico"]:
        episodes = episodes.filter(technician_name__in=values["tecnico"])
    if values["fornecedor"]:
        taxes = [
            tax for value in values["fornecedor"] if (tax := complete_tax_id(value))
        ]
        queries = [
            search_text(value)
            for value in values["fornecedor"]
            if not complete_tax_id(value)
        ]
        matches = []
        if queries:
            # Portable accent-insensitive matching, scoped to authorized episodes.
            # Completed CNPJ selections use the indexed equality path above.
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
                if any(
                    query in search_text(name) or query in search_text(tax)
                    for query in queries
                )
            ]
        if taxes:
            episodes = episodes.alias(
                filter_supplier_tax=unmasked_tax_expression(F("supplier__tax_id"))
            )
            episodes = episodes.filter(
                Q(supplier__tax_id__in=taxes)
                | Q(filter_supplier_tax__in=taxes)
                | Q(supplier_id__in=matches)
            )
        else:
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
        raw_tax = row["supplier__tax_id"] or ""
        supplier = complete_tax_id(raw_tax) or raw_tax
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
    selected = filter_selections(selected)
    parents = {
        "regiao": ("segmento",),
        "tecnico": ("regiao", "segmento"),
        "fornecedor": ("regiao", "tecnico", "segmento"),
        "segmento": (),
    }
    allowed = set()
    for row in data["links"]:
        if all(
            not selected[parent] or row[FILTER_KEYS.index(parent)] in selected[parent]
            for parent in parents[field]
        ):
            allowed.add(row[FILTER_KEYS.index(field)])
    return [item for item in data["fields"][field] if item["value"] in allowed]


def operation_filter_context(authorized_episodes, params):
    data = build_filter_data(authorized_episodes, filter_selections(params))
    return operation_context_from_data(data, params)


def operation_context_from_data(data, params):
    """Render the shared controls for authorized current or historical links."""
    selected = filter_selections(params)
    legacy = filter_values(params)
    data = {**data, "selected": selected}
    options = {key: compatible_options(data, selected, key) for key in FILTER_KEYS}
    unavailable = {
        key: [
            value
            for value in selected[key]
            if value not in {item["value"] for item in options[key]}
        ]
        for key in FILTER_KEYS
    }
    labels = {"regiao": "Região", "tecnico": "Técnico", "segmento": "Segmento"}
    rendered_options = {
        key: options[key]
        + [
            {
                "value": value,
                "text": value if key == "fornecedor" else labels[key] + " indisponível",
            }
            for value in unavailable[key]
        ]
        for key in FILTER_KEYS
    }
    return {
        "filter_data": data,
        "regions": options["regiao"],
        "technicians": [item["value"] for item in options["tecnico"]],
        "segments": options["segmento"],
        "selected_filters": selected,
        "operation_options": rendered_options,
        "selected_region": legacy["regiao"],
        "selected_technician": legacy["tecnico"],
        "supplier_q": legacy["fornecedor"],
        "selected_segment": legacy["segmento"],
        "region_unavailable": bool(unavailable["regiao"]),
        "technician_unavailable": bool(unavailable["tecnico"]),
        "segment_unavailable": bool(unavailable["segmento"]),
        "board_region_query": parameter_query(
            {"regiao": selected["regiao"]}, ["regiao"]
        ),
    }

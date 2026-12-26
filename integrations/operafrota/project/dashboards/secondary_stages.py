"""Distinct current plates by RAC secondary stage and GF primary stage."""

from vehicles.filtering import search_text
from imports_app.secondary_stages import confirmed_gf_primary_stages


def secondary_stage_groups(episodes):
    groups = {
        "rac": {
            "key": "rac",
            "title": "RAC + ZARP",
            "stage_label": "Etapa secundária",
            "plates": set(),
            "stages": {},
        },
        "gf": {
            "key": "gf",
            "title": "GF + ASSINATURA",
            "stage_label": "Etapa primária",
            "plates": set(),
            "stages": {},
        },
    }
    rows = list(
        episodes.order_by()
        .values_list(
            "vehicle_id",
            "vehicle__plate",
            "service_order",
            "vehicle__segment",
            "bi_secondary_stage",
            "bi_primary_stage",
            "supplier__tax_id",
        )
        .distinct()
        .iterator()
    )
    source_stages = confirmed_gf_primary_stages({row[3] for row in rows})
    for vehicle, plate, order, segment, secondary_stage, primary_stage, tax in rows:
        raw_stage = secondary_stage
        if segment in {"GF", "MEOO"}:
            raw_stage = primary_stage
            source = source_stages.get((segment, plate, order))
            if source is not None and source[1] == (tax or ""):
                raw_stage = source[0]
        # The RAC upload contains both RAC and ZARP. GF uploads also contain MEOO.
        key = "rac" if segment == "RAC" else "gf" if segment in {"GF", "MEOO"} else None
        if key is None:
            continue
        group = groups[key]
        group["plates"].add(vehicle)
        label = " ".join((raw_stage or "").split())
        stage_key = search_text(label) or search_text("Não informada")
        stage = group["stages"].setdefault(
            stage_key, {"label": label or "Não informada", "plates": set()}
        )
        if label and (label.casefold(), label) < (
            stage["label"].casefold(),
            stage["label"],
        ):
            stage["label"] = label
        stage["plates"].add(vehicle)
    result = []
    for group in groups.values():
        stages = sorted(
            (
                {"label": stage["label"], "count": len(stage["plates"])}
                for stage in group["stages"].values()
            ),
            key=lambda item: (-item["count"], search_text(item["label"])),
        )
        total = len(group["plates"])
        result.append(
            {
                "key": group["key"],
                "title": group["title"],
                "stage_label": group["stage_label"],
                "total": total,
                "stages": stages,
                "overlap": sum(stage["count"] for stage in stages) > total,
            }
        )
    return result

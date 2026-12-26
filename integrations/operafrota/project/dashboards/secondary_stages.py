"""Distinct current plates per imported secondary stage in each source group."""

from vehicles.filtering import search_text


def secondary_stage_groups(episodes):
    groups = {
        "rac": {"key": "rac", "title": "RAC + ZARP", "plates": set(), "stages": {}},
        "gf": {"key": "gf", "title": "GF + ASSINATURA", "plates": set(), "stages": {}},
    }
    for vehicle, segment, raw_stage in (
        episodes.order_by()
        .values_list("vehicle_id", "vehicle__segment", "bi_secondary_stage")
        .distinct()
        .iterator()
    ):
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
                "total": total,
                "stages": stages,
                "overlap": sum(stage["count"] for stage in stages) > total,
            }
        )
    return result

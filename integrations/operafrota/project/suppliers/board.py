"""Authorized supplier/region stock and movements between confirmed daily bases."""

from collections import Counter, defaultdict
from django.utils import timezone

from accounts.access import visible_episodes, visible_suppliers
from tracking.models import DailySnapshot, DailySnapshotItem
from vehicles.filtering import filter_selections, parameter_values, search_text
from vehicles.branches import branch_key, branch_label, branch_sort
from vehicles.models import Region
from vehicles.segments import SEGMENT_LABELS

UNKNOWN_BRANCH = "Ramo não informado"
UNKNOWN_REGION = "Sem região"


def supplier_board(user, params):
    suppliers = {
        supplier.pk: supplier
        for supplier in visible_suppliers(user).select_related("region")
    }
    # Saved BI rows and history use the same authorized plate/SS boundary.
    episodes = list(
        visible_episodes(user)
        .filter(vehicle__is_deleted=False)
        .values_list(
            "vehicle__plate",
            "service_order",
            "region_id",
            "supplier_id",
            "vehicle__segment",
            "bi_present",
            "closed_at",
        )
    )
    allowed = {
        (plate, order)
        for plate, order, _, supplier, *_ in episodes
        if supplier is None or supplier in suppliers
    }
    authorized_segments = {
        segment
        for _, _, _, supplier, segment, *_ in episodes
        if supplier is None or supplier in suppliers
    }
    regions = dict(Region.objects.values_list("pk", "code"))
    rows = {}

    def row_for(region_id, supplier_id):
        key = (region_id, supplier_id)
        if key not in rows:
            supplier = suppliers.get(supplier_id)
            branch = " ".join(supplier.activity_branch.split()) if supplier else ""
            rows[key] = {
                "region_id": str(region_id) if region_id is not None else "none",
                "region": regions.get(region_id, UNKNOWN_REGION),
                "supplier": supplier,
                "name": supplier.display_name if supplier else "Sem fornecedor",
                "branch": branch_label(branch),
                "branch_key": branch_key(branch),
                "plates": {segment: set() for segment in SEGMENT_LABELS},
                "segments": set(),
                "includes_nde12": False,
            }
        return rows[key]

    pairs = {
        segment: list(
            DailySnapshot.objects.filter(
                segment=segment, snapshot_date__lte=timezone.localdate()
            ).order_by("-snapshot_date")[:2]
        )
        for segment in SEGMENT_LABELS
    }
    bases = {base.pk: base for pair in pairs.values() for base in pair}
    items = list(
        DailySnapshotItem.objects.filter(snapshot_id__in=bases).values_list(
            "snapshot_id", "plate", "service_order", "region_id", "supplier_id"
        )
    )
    item_counts = Counter(item[0] for item in items)
    rac_base = pairs["RAC"][0] if pairs["RAC"] else None
    rac_regions = defaultdict(set)
    if (
        rac_base
        and rac_base.attribution_captured
        and item_counts[rac_base.pk] == rac_base.stock
    ):
        # Resolve a visible CNPJ from the full confirmed RAC reference, not a
        # partially visible subset. Plate counts remain portfolio-scoped below.
        for snapshot_id, _, _, region, supplier in items:
            if (
                snapshot_id == rac_base.pk
                and supplier in suppliers
                and regions.get(region, "").strip().upper() in {"NDE2", "NDE3", "NDE4"}
            ):
                rac_regions[supplier].add(region)
    subdivisions = {
        supplier: next(iter(choices))
        for supplier, choices in rac_regions.items()
        if len(choices) == 1
    }

    def allocated_region(region, supplier, segment):
        if (
            segment in ("GF", "MEOO")
            and regions.get(region, "").strip().upper() == "NDE12"
        ):
            return subdivisions.get(supplier, region)
        return region

    contents = defaultdict(lambda: defaultdict(set))
    mapped_current = set()
    relevant_segments = set()
    for snapshot_id, plate, order, region, supplier in items:
        segment = bases[snapshot_id].segment
        if (plate, order) not in allowed:
            continue
        relevant_segments.add(segment)
        if not bases[snapshot_id].attribution_captured:
            continue
        if (
            supplier is not None and supplier not in suppliers
        ) or region not in regions:
            continue
        key = (allocated_region(region, supplier, segment), supplier)
        row_for(*key)["segments"].add(segment)
        if key[0] != region and snapshot_id == pairs[segment][0].pk:
            mapped_current.add((snapshot_id, key))
        contents[snapshot_id][key].add(plate)
    ready = {
        segment: len(pair) == 2
        and all(
            base.attribution_captured and item_counts[base.pk] == base.stock
            for base in pair
        )
        for segment, pair in pairs.items()
    }
    captured_gf_segments = {
        segment
        for segment, pair in pairs.items()
        if segment in ("GF", "MEOO")
        and pair
        and pair[0].attribution_captured
        and item_counts[pair[0].pk] == pair[0].stock
    }
    # GF uploads record both segments with the original CNPJ and Distrital.
    for segment in captured_gf_segments:
        for key, plates in contents[pairs[segment][0].pk].items():
            row = row_for(*key)
            row["plates"][segment].update(plates)
            row["segments"].add(segment)
            row["includes_nde12"] |= (pairs[segment][0].pk, key) in mapped_current
    # RAC and legacy GF bases keep their current authorized episode counts.
    for plate, _, region, supplier, segment, present, closed in episodes:
        if (
            (supplier is not None and supplier not in suppliers)
            or segment not in SEGMENT_LABELS
            or segment in captured_gf_segments
        ):
            continue
        if present and closed is None:
            target = allocated_region(region, supplier, segment)
            row = row_for(target, supplier)
            row["plates"][segment].add(plate)
            row["segments"].add(segment)
            row["includes_nde12"] |= target != region
    active_segments = {segment for row in rows.values() for segment in row["segments"]}
    active_segments.update(relevant_segments)
    active_segments.update(
        segment
        for segment, pair in pairs.items()
        if segment in authorized_segments
        and any(item_counts[base.pk] != base.stock for base in pair)
    )
    # An unattributed old base could belong to any row. Do not assume it was empty.
    uncertain_segments = {segment for segment in active_segments if not ready[segment]}
    # History supplies movements; only rows with current plates belong on the board.
    rows = {key: row for key, row in rows.items() if any(row["plates"].values())}
    selected_regions = filter_selections(params)["regiao"]
    selected_branches = list(
        dict.fromkeys(
            value if value == "__none__" else branch_key(value)
            for value in parameter_values(params, "ramo")
        )
    )
    region_options = sorted(
        {row["region_id"]: row["region"] for row in rows.values()}.items(),
        key=lambda item: item[1].casefold(),
    )
    branch_options = sorted(
        {
            row["branch_key"]: row["branch"]
            for row in rows.values()
            if not selected_regions or row["region_id"] in selected_regions
        }.items(),
        key=lambda item: branch_sort(item[1]),
    )
    grouped = {}
    totals = {segment: set() for segment in SEGMENT_LABELS}
    for key, row in sorted(
        rows.items(),
        key=lambda item: (
            item[1]["region"].casefold(),
            branch_sort(item[1]["branch"]),
            -len(set().union(*item[1]["plates"].values())),
            search_text(item[1]["name"]),
        ),
    ):
        if selected_regions and row["region_id"] not in selected_regions:
            continue
        if selected_branches and row["branch_key"] not in selected_branches:
            continue
        required = (row["segments"] or active_segments) | uncertain_segments
        row["movement"] = None
        if required and all(ready.get(segment, False) for segment in required):
            current = set().union(
                *(contents[pairs[segment][0].pk][key] for segment in required)
            )
            previous = set().union(
                *(contents[pairs[segment][1].pk][key] for segment in required)
            )
            row["movement"] = {
                "added": len(current - previous),
                "removed": len(previous - current),
            }
        row["counts"] = {
            segment: len(plates) for segment, plates in row["plates"].items()
        }
        row["total"] = len(set().union(*row["plates"].values()))
        region = grouped.setdefault(
            row["region_id"],
            {
                "id": row["region_id"],
                "name": row["region"],
                "branches": {},
                "plates": set(),
            },
        )
        branch = region["branches"].setdefault(
            row["branch_key"],
            {
                "name": row["branch"],
                "rows": [],
            },
        )
        branch["rows"].append(row)
        region["plates"].update(set().union(*row["plates"].values()))
        for segment, plates in row["plates"].items():
            totals[segment].update(plates)
    return {
        "region_groups": list(grouped.values()),
        "total_plates": len(set().union(*totals.values())),
        "segment_totals": {
            SEGMENT_LABELS[segment]: len(totals[segment])
            for segment in ("RAC", "GF", "MEOO")
        },
        "regions": region_options,
        "branches": branch_options,
        "selected_region": selected_regions[-1] if selected_regions else "",
        "selected_branch": selected_branches[-1] if selected_branches else "",
        "selected_regions": selected_regions,
        "selected_branches": selected_branches,
        "unavailable_regions": [
            value for value in selected_regions if value not in dict(region_options)
        ],
        "unavailable_branches": [
            value for value in selected_branches if value not in dict(branch_options)
        ],
        "region_unavailable": any(
            value not in dict(region_options) for value in selected_regions
        ),
        "branch_unavailable": any(
            value not in dict(branch_options) for value in selected_branches
        ),
        "board_filter_data": [
            {
                "region": region_id,
                "branches": sorted(
                    {
                        row["branch_key"]
                        for row in rows.values()
                        if row["region_id"] == region_id
                    }
                ),
            }
            for region_id, _ in region_options
        ],
        "all_branches": sorted(
            {row["branch_key"]: row["branch"] for row in rows.values()}.items(),
            key=lambda item: branch_sort(item[1]),
        ),
        "comparison_bases": [
            {
                "label": SEGMENT_LABELS[segment],
                "current": pair[0].snapshot_date,
                "previous": pair[1].snapshot_date if len(pair) == 2 else None,
                "ready": ready[segment],
            }
            for segment, pair in pairs.items()
            if pair and segment in active_segments
        ],
    }

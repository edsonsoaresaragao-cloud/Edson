"""Authorized supplier/region stock and movements between confirmed daily bases."""

from collections import defaultdict
from django.utils import timezone

from accounts.access import visible_episodes, visible_suppliers
from tracking.models import DailySnapshot, DailySnapshotItem
from vehicles.filtering import filter_values, search_text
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
    # Operational status does not change authorization of saved BI rows and history.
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

    def allocation(region_id, supplier_id):
        # The board groups the whole CNPJ in its registered district, across BI files.
        if supplier_id in suppliers:
            region_id = suppliers[supplier_id].region_id
        return (region_id if region_id in regions else None, supplier_id)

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
    contents = defaultdict(lambda: defaultdict(set))
    item_counts = defaultdict(int)
    relevant_segments = set()
    for item in DailySnapshotItem.objects.filter(snapshot_id__in=bases).values_list(
        "snapshot_id", "plate", "service_order", "region_id", "supplier_id"
    ):
        snapshot_id, plate, order, region, supplier = item
        item_counts[snapshot_id] += 1
        if (plate, order) not in allowed:
            continue
        relevant_segments.add(bases[snapshot_id].segment)
        if not bases[snapshot_id].attribution_captured:
            continue
        if supplier is not None and supplier not in suppliers:
            continue
        key = allocation(region, supplier)
        row_for(*key)["segments"].add(bases[snapshot_id].segment)
        contents[snapshot_id][key].add(plate)
    ready = {
        segment: len(pair) == 2
        and all(
            base.attribution_captured and item_counts[base.pk] == base.stock
            for base in pair
        )
        for segment, pair in pairs.items()
    }
    captured_segments = {
        segment
        for segment, pair in pairs.items()
        if pair
        and pair[0].attribution_captured
        and item_counts[pair[0].pk] == pair[0].stock
    }
    # Count the saved BI rows, rather than mutable operational fields or manual tasks.
    for segment in captured_segments:
        for key, plates in contents[pairs[segment][0].pk].items():
            row = row_for(*key)
            row["plates"][segment].update(plates)
            row["segments"].add(segment)
    # Legacy bases without complete attribution keep their authorized current records.
    for plate, _, region, supplier, segment, present, closed in episodes:
        if (
            (supplier is not None and supplier not in suppliers)
            or segment not in SEGMENT_LABELS
            or segment in captured_segments
        ):
            continue
        if present and closed is None:
            row = row_for(*allocation(region, supplier))
            row["plates"][segment].add(plate)
            row["segments"].add(segment)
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
    selected_region = filter_values(params)["regiao"]
    selected_branch = params.get("ramo", "").strip()
    if selected_branch and selected_branch != "__none__":
        selected_branch = branch_key(selected_branch)
    region_options = sorted(
        {row["region_id"]: row["region"] for row in rows.values()}.items(),
        key=lambda item: item[1].casefold(),
    )
    branch_options = sorted(
        {
            row["branch_key"]: row["branch"]
            for row in rows.values()
            if not selected_region or row["region_id"] == selected_region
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
        if selected_region and row["region_id"] != selected_region:
            continue
        if selected_branch and row["branch_key"] != selected_branch:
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
        "selected_region": selected_region,
        "selected_branch": selected_branch,
        "region_unavailable": bool(
            selected_region and selected_region not in dict(region_options)
        ),
        "branch_unavailable": bool(
            selected_branch and selected_branch not in dict(branch_options)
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

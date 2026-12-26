"""Compare saved BI plates within the user's current, filtered portfolio."""

from accounts.access import visible_episodes
from tracking.models import DailySnapshot, DailySnapshotItem
from vehicles.filtering import SEGMENTS, apply_episode_filters, filter_selections
from vehicles.segments import segment_label
from vehicles.technicians import with_technician_names


def filtered_plate_history(user, params, current_plates):
    selected = filter_selections(params)
    unavailable = {
        "previous_stock": None,
        "new": None,
        "finished": None,
        "net": None,
        "history_bases": [],
    }
    # A snapshot fixes the source segment. A vehicle's current segment may have
    # changed since that import, so do not reassign its historical membership.
    attribution = {**selected, "segmento": ""}
    scope = apply_episode_filters(
        with_technician_names(visible_episodes(user)),
        attribution,
        include_search=False,
    )
    rows = list(
        scope.order_by()
        .values_list("vehicle__plate", "service_order", "vehicle__segment")
        .distinct()
    )
    allowed_keys = {(plate, order) for plate, order, _ in rows}
    pairs = {
        segment: list(
            DailySnapshot.objects.filter(segment=segment).order_by("-snapshot_date")[:2]
        )
        for segment in SEGMENTS
    }
    previous = {
        segment: bases[1] for segment, bases in pairs.items() if len(bases) == 2
    }
    details = {base.pk: [] for base in previous.values()}
    for snapshot_id, plate, order in DailySnapshotItem.objects.filter(
        snapshot_id__in=details
    ).values_list("snapshot_id", "plate", "service_order"):
        details[snapshot_id].append((plate, order))
    scoped_previous = {
        segment: {
            plate for plate, order in details[base.pk] if (plate, order) in allowed_keys
        }
        for segment, base in previous.items()
    }
    if selected["segmento"]:
        segments = set(selected["segmento"]) & SEGMENTS.keys()
    else:
        segments = {
            segment
            for plate, _, segment in rows
            if plate in current_plates and segment in SEGMENTS
        }
        segments.update(
            segment for segment, plates in scoped_previous.items() if plates
        )
        if not segments:
            segments = {segment for segment, bases in pairs.items() if bases}
    missing = sorted(segment for segment in segments if segment not in previous)
    incomplete = sorted(
        segment
        for segment in segments - set(missing)
        if len(details[previous[segment].pk]) != previous[segment].stock
    )
    if not any(pairs.values()):
        return {
            **unavailable,
            "history_message": "Importe duas bases em datas diferentes para comparar as placas.",
        }
    if missing or incomplete:
        return {
            **unavailable,
            "history_message": (
                "Histórico ainda sem duas bases detalhadas para "
                + ", ".join(sorted(set(missing + incomplete)))
                + ". As placas atuais seguem os filtros selecionados."
            ),
        }
    previous_plates = set().union(
        *(scoped_previous.get(segment, set()) for segment in segments)
    )
    return {
        "previous_stock": len(previous_plates),
        "new": len(current_plates - previous_plates),
        "finished": len(previous_plates - current_plates),
        "net": len(current_plates) - len(previous_plates),
        "history_message": "Placas atuais comparadas à base anterior, conforme a carteira atual.",
        "history_bases": [
            {
                "segment": segment,
                "segment_label": segment_label(segment),
                "previous": previous[segment].snapshot_date,
                "current": pairs[segment][0].snapshot_date,
            }
            for segment in sorted(segments)
        ],
    }

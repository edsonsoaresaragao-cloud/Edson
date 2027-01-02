"""Read-only completed plate/SS pairs from daily bases and delivery confirmations."""

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from django.contrib.contenttypes.models import ContentType
from django.db.models import Count, F, Max
from django.utils import timezone

from audits.models import AuditEvent
from imports_app.models import ImportJob
from tracking.models import (
    DailySnapshot,
    DailySnapshotItem,
    DeliveryConfirmation,
    Episode,
)
from vehicles.filtering import complete_tax_id


def pair_key(plate, service_order):
    return tuple(
        re.sub(r"[\s-]+", "", str(value)).upper() for value in (plate, service_order)
    )


def family(segment):
    return "GF" if segment == "MEOO" else segment


@dataclass
class Conclusion:
    plate: str
    service_order: str
    episode_id: int | None
    supplier: object
    confirmed_date: object
    confirmed_at: object
    source: str
    regions: tuple = ()


def week_conclusions(monday):
    """Each pair once after its most recent appearance/reopening, regardless of source."""
    now, today = timezone.now(), timezone.localdate()
    sunday = monday + timedelta(days=6)
    records = DeliveryConfirmation.objects.filter(
        confirmed_update__isnull=False,
        confirmed_date__lte=today,
        confirmed_at__lte=now,
        episode__is_deleted=False,
        episode__vehicle__is_deleted=False,
    )
    job_days, valid_days = set(), {}
    for segment, state, moment in (
        ImportJob.objects.filter(confirmed_at__lte=now, segment__in=("GF", "RAC"))
        .order_by("confirmed_at", "pk")
        .values_list("segment", "state", "confirmed_at")
    ):
        key = (timezone.localtime(moment).date(), segment)
        job_days.add(key)
        if state == ImportJob.State.DONE:
            valid_days[key] = moment
    metadata = {
        item["pk"]: item
        for item in DailySnapshot.objects.filter(snapshot_date__lte=today).values(
            "pk", "snapshot_date", "segment", "stock", "attribution_captured"
        )
    }
    invalid_ids = {
        pk
        for pk, item in metadata.items()
        if (item["snapshot_date"], family(item["segment"])) in job_days
        and (item["snapshot_date"], family(item["segment"])) not in valid_days
    }
    weekly_ids = [
        pk
        for pk, item in metadata.items()
        if monday <= item["snapshot_date"] <= sunday
        and item["attribution_captured"]
        and (item["snapshot_date"], family(item["segment"])) in valid_days
    ]
    plates = set(
        records.filter(confirmed_date__range=(monday, sunday)).values_list(
            "plate", flat=True
        )
    )
    plates.update(
        DailySnapshotItem.objects.filter(snapshot_id__in=weekly_ids).values_list(
            "plate", flat=True
        )
    )
    if not plates:
        return []
    appearances = DailySnapshotItem.objects.filter(
        plate__in=plates, snapshot__snapshot_date__lte=today
    ).exclude(snapshot_id__in=invalid_ids)
    last_open = {}
    for plate, order, day in (
        appearances.order_by()
        .values_list("plate", "service_order")
        .annotate(day=Max("snapshot__snapshot_date"))
    ):
        key = pair_key(plate, order)
        last_open[key] = max(day, last_open.get(key, day))
    day_items = defaultdict(list)
    for item in appearances.filter(
        snapshot__snapshot_date__in=set(last_open.values())
    ).select_related("snapshot", "supplier__region", "region"):
        key = pair_key(item.plate, item.service_order)
        if item.snapshot.snapshot_date == last_open[key]:
            day_items[key].append(item)
    next_bases = {
        (item["snapshot_date"], item["segment"]): pk for pk, item in metadata.items()
    }
    needed = set()
    for items in day_items.values():
        for item in items:
            needed.add(item.snapshot_id)
            following = next_bases.get(
                (item.snapshot.snapshot_date + timedelta(days=1), item.snapshot.segment)
            )
            if following:
                needed.add(following)
    complete = set(
        DailySnapshot.objects.filter(pk__in=needed, attribution_captured=True)
        .annotate(actual=Count("items"))
        .filter(actual=F("stock"))
        .values_list("pk", flat=True)
    )
    complete = {
        pk
        for pk in complete
        if (metadata[pk]["snapshot_date"], family(metadata[pk]["segment"]))
        in valid_days
    }
    episodes = list(
        Episode.all_objects.filter(vehicle__plate__in=plates)
        .select_related("vehicle")
        .order_by("pk")
    )
    live, deleted = defaultdict(list), set()
    episode_keys = {}
    for episode in episodes:
        key = pair_key(episode.vehicle.plate, episode.service_order)
        episode_keys[episode.pk] = key
        if episode.is_deleted or episode.vehicle.is_deleted:
            deleted.add(key)
        else:
            live[key].append(episode)
    reopened = {}
    for pk, moment in (
        AuditEvent.objects.filter(
            action="reopen",
            content_type=ContentType.objects.get_for_model(Episode),
            object_id__in=episode_keys,
        )
        .order_by()
        .values_list("object_id")
        .annotate(moment=Max("created_at"))
    ):
        key = episode_keys[pk]
        reopened[key] = max(moment, reopened.get(key, moment))
    candidates = []
    for record in (
        records.filter(plate__in=plates)
        .select_related(
            "confirmed_supplier__region", "episode__supplier__region", "episode__region"
        )
        .order_by("confirmed_at", "pk")
    ):
        if record.prorrogated_at:
            continue
        supplier = (
            record.confirmed_supplier
            if record.supplier_captured
            else record.episode.supplier
        )
        region = (
            supplier.region.code
            if supplier and supplier.region_id
            else record.episode.region.code
        )
        candidates.append(
            Conclusion(
                record.plate,
                record.service_order,
                record.episode_id,
                supplier,
                record.confirmed_date,
                record.confirmed_at,
                "Entrega confirmada",
                (region,),
            )
        )
    for key, items in day_items.items():
        day = last_open[key]
        if key in deleted and key not in live:
            continue
        if not all(
            item.snapshot_id in complete
            and next_bases.get((day + timedelta(days=1), item.snapshot.segment))
            in complete
            for item in items
        ):
            continue
        taxes = {
            complete_tax_id(item.supplier.tax_id) if item.supplier else None
            for item in items
        }
        supplier = items[0].supplier if len(taxes) == 1 else None
        matching = [
            ep for ep in live[key] if supplier and ep.supplier_id == supplier.pk
        ] or live[key]
        episode_id = matching[-1].pk if matching else None
        candidates.append(
            Conclusion(
                items[0].plate,
                items[0].service_order,
                episode_id,
                supplier,
                day,
                timezone.make_aware(datetime.combine(day, time.max)),
                "Saída na importação",
                tuple(sorted({item.region.code for item in items if item.region_id})),
            )
        )
    first = {}
    for item in sorted(candidates, key=lambda item: (item.confirmed_at, item.source)):
        key = pair_key(item.plate, item.service_order)
        if (
            key in first
            or last_open.get(key, item.confirmed_date) > item.confirmed_date
        ):
            continue
        if key in reopened and reopened[key] > item.confirmed_at:
            continue
        first[key] = item
    return [item for item in first.values() if monday <= item.confirmed_date <= sunday]

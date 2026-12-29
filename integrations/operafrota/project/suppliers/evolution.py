"""Supplier movements observed in saved, authorized daily source comparisons."""

from calendar import monthrange
from collections import Counter, defaultdict
from datetime import date, timedelta
from functools import lru_cache

from django.utils import timezone

from accounts.access import visible_episodes, visible_suppliers
from tracking.models import FirstDailySnapshot, FirstDailySnapshotItem
from imports_app.models import ImportJob
from vehicles.filtering import (
    FILTER_KEYS,
    complete_tax_id,
    filter_selections,
    format_tax_id,
    operation_context_from_data,
    search_text,
)
from vehicles.models import Region
from vehicles.segments import SEGMENT_LABELS
from vehicles.technicians import (
    UNASSIGNED_TECHNICIAN,
    supplier_technician_name,
    with_supplier_technicians,
)

WEEKDAYS = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")


def dates_between(start, end):
    for offset in range((end - start).days + 1):
        yield start + timedelta(days=offset)


def month_end(start):
    return start.replace(day=monthrange(start.year, start.month)[1])


def previous_day(day):
    return day - timedelta(days=1) if day > date.min else None


def _month_weeks(days, today):
    groups = []
    for day in days:
        if not groups or day["date"].weekday() == 0:
            groups.append([])
        groups[-1].append(day)
    weeks = []
    for number, group in enumerate(groups, 1):
        available = [day for day in group if day["available"]]
        added = sum(day["added"] for day in available) if available else None
        removed = sum(day["removed"] for day in available) if available else None
        weeks.append(
            {
                "number": number,
                "start": group[0]["date"],
                "end": group[-1]["date"],
                "known": len(available),
                "elapsed": sum(day["date"] <= today for day in group),
                "partial": len(available) < len(group),
                "added": added,
                "removed": removed,
                "net": added - removed if available else None,
            }
        )
    return weeks


def _period(start, end, today, required, bases, counts, contents):
    def complete(day):
        return (
            all(
                segment in bases.get(day, {})
                and bases[day][segment].attribution_captured
                and counts[bases[day][segment].pk] == bases[day][segment].stock
                for segment in required
            )
            and len(
                {bases[day][segment].source_id for segment in required & {"GF", "MEOO"}}
            )
            <= 1
        )

    def stock(day):
        combined = defaultdict(set)
        for segment in required:
            for supplier, plates in contents[bases[day][segment].pk].items():
                combined[supplier].update(plates)
        return combined

    common = sorted(day for day, group in bases.items() if required <= group.keys())
    days = []
    for day in dates_between(start, end):
        previous = previous_day(day)
        item = {
            "date": day,
            "weekday": WEEKDAYS[day.weekday()],
            "added": None,
            "removed": None,
            "counts": {},
            "available": False,
            "baseline": None,
        }
        if day > today:
            item["reason"] = "Aguardando a data"
        elif not required:
            item.update(
                added=0, removed=0, available=True, reason="Sem placas no recorte"
            )
        elif day not in common:
            missing = required - bases.get(day, {}).keys()
            item["reason"] = "Sem primeira base de " + ", ".join(
                SEGMENT_LABELS[segment] for segment in sorted(missing)
            )
        elif not complete(day):
            item["reason"] = (
                "Primeiro arquivo indisponível ou sem detalhamento completo"
            )
        else:
            if not complete(previous):
                item["reason"] = "Sem primeira base completa do dia anterior"
            else:
                current, before = stock(day), stock(previous)
                item["counts"] = {
                    supplier: (
                        len(current[supplier] - before[supplier]),
                        len(before[supplier] - current[supplier]),
                    )
                    for supplier in current.keys() | before.keys()
                }
                item.update(
                    available=True,
                    baseline=previous,
                    added=sum(value[0] for value in item["counts"].values()),
                    removed=sum(value[1] for value in item["counts"].values()),
                    reason="Comparação disponível",
                )
        days.append(item)
    known = sum(day["available"] for day in days)
    elapsed = sum(day["date"] <= today for day in days)
    added = sum(day["added"] for day in days if day["available"]) if known else None
    removed = sum(day["removed"] for day in days if day["available"]) if known else None
    return {
        "start": start,
        "end": end,
        "days": days,
        "known": known,
        "elapsed": elapsed,
        "partial": known < elapsed or end > today,
        "added": added,
        "removed": removed,
        "net": added - removed if known else None,
    }


def supplier_evolution(user, params, week_start, month_start):
    today = timezone.localdate()
    week_end = week_start + timedelta(days=6)
    previous_month = (month_start - timedelta(days=1)).replace(day=1)
    windows = (
        (week_start, week_end),
        (month_start, month_end(month_start)),
        (previous_month, month_end(previous_month)),
    )
    horizon = min(today, max(end for _, end in windows))
    selected = filter_selections(params)
    suppliers = {
        supplier.pk: supplier
        for supplier in with_supplier_technicians(
            visible_suppliers(user)
        ).select_related("owner", "region")
    }
    technicians = {
        pk: supplier_technician_name(supplier) for pk, supplier in suppliers.items()
    }
    regions = {region.pk: region for region in Region.objects.all()}
    episodes = list(
        visible_episodes(user)
        .filter(vehicle__is_deleted=False)
        .values_list(
            "vehicle__plate",
            "service_order",
            "region_id",
            "supplier_id",
            "vehicle__segment",
        )
    )
    allowed = {
        (plate, order)
        for plate, order, _, supplier, _ in episodes
        if supplier is None or supplier in suppliers
    }
    metadata = list(
        FirstDailySnapshot.objects.filter(
            segment__in=SEGMENT_LABELS,
            snapshot_date__lte=horizon,
            source__state=ImportJob.State.DONE,
            source__confirmed_at__lte=timezone.now(),
        )
        .select_related("source")
        .only(
            "pk",
            "snapshot_date",
            "segment",
            "stock",
            "attribution_captured",
            "source__id",
            "source__segment",
            "source__confirmed_at",
        )
        .order_by("snapshot_date", "segment")
    )
    by_date = defaultdict(dict)
    for base in metadata:
        by_date[base.snapshot_date][base.segment] = base
    reference = next(
        (base for base in reversed(metadata) if base.segment == "RAC"), None
    )
    subdivisions = {}
    if reference and reference.attribution_captured:
        reference_rows = list(reference.items.values_list("region_id", "supplier_id"))
        if len(reference_rows) == reference.stock:
            choices = defaultdict(set)
            for region, supplier in reference_rows:
                if (
                    supplier in suppliers
                    and region in regions
                    and regions[region].code.strip().upper() in {"NDE2", "NDE3", "NDE4"}
                ):
                    choices[supplier].add(region)
            subdivisions = {
                supplier: next(iter(values))
                for supplier, values in choices.items()
                if len(values) == 1
            }

    fields = {key: {} for key in FILTER_KEYS}
    links, needed, current_suppliers = set(), set(), set()

    @lru_cache(maxsize=None)
    def attributes(region, supplier_id, segment):
        # One RAC reference maps both sides, so a reference update is not a movement.
        if (
            segment in {"GF", "MEOO"}
            and region in regions
            and regions[region].code.strip().upper() == "NDE12"
        ):
            region = subdivisions.get(supplier_id, region)
        supplier = suppliers.get(supplier_id)
        region_key = str(region) if region is not None else "none"
        technician = technicians.get(supplier_id, UNASSIGNED_TECHNICIAN)
        tax = supplier.tax_id if supplier else ""
        name = supplier.display_name if supplier else "Sem fornecedor"
        values = (region_key, technician, tax, segment)
        fields["regiao"][region_key] = {
            "value": region_key,
            "text": regions[region].code if region in regions else "Sem região",
            "search": regions[region].name if region in regions else "",
        }
        fields["tecnico"][technician] = {"value": technician, "text": technician}
        if tax:
            fields["fornecedor"][tax] = {
                "value": tax,
                "text": name,
                "tax": format_tax_id(tax),
                "search": tax,
            }
        if segment in SEGMENT_LABELS:
            fields["segmento"][segment] = {
                "value": segment,
                "text": SEGMENT_LABELS[segment],
                "search": segment,
            }
        links.add(values)
        matches = all(
            not selected[key] or values[index] in selected[key]
            for index, key in ((0, "regiao"), (1, "tecnico"))
        )
        if selected["fornecedor"]:
            matches &= any(
                (
                    complete_tax_id(value) == tax
                    if complete_tax_id(value)
                    else search_text(value) in search_text(name)
                    or search_text(value) in search_text(tax)
                )
                for value in selected["fornecedor"]
            )
        if matches and segment in SEGMENT_LABELS:
            needed.add(segment)
        return matches and (not selected["segmento"] or segment in selected["segmento"])

    for _, _, region, supplier, segment in episodes:
        if (supplier is None or supplier in suppliers) and attributes(
            region, supplier, segment
        ):
            current_suppliers.add(supplier)
    initial = {
        base.pk
        for base in metadata
        if any(start <= base.snapshot_date <= end for start, end in windows)
    }
    # The previous calendar day is the only baseline; gaps are not bridged.
    for start, _ in windows:
        for segment in SEGMENT_LABELS:
            prior = next(
                (
                    base
                    for base in reversed(metadata)
                    if base.segment == segment
                    and base.snapshot_date == previous_day(start)
                ),
                None,
            )
            if prior:
                initial.add(prior.pk)
    catalog = {base.pk: base for base in metadata}
    contents = defaultdict(lambda: defaultdict(set))
    counts, loaded = Counter(), set()

    def load(ids):
        ids = set(ids) - loaded
        for snapshot, plate, order, region, supplier in (
            FirstDailySnapshotItem.objects.filter(snapshot_id__in=ids)
            .values_list(
                "snapshot_id", "plate", "service_order", "region_id", "supplier_id"
            )
            .iterator(chunk_size=2000)
        ):
            counts[snapshot] += 1
            if (plate, order) not in allowed or (
                supplier is not None and supplier not in suppliers
            ):
                continue
            if attributes(region, supplier, catalog[snapshot].segment):
                contents[snapshot][supplier].add(plate)
        loaded.update(ids)

    load(initial)
    required = (
        set(selected["segmento"]) & SEGMENT_LABELS.keys()
        if selected["segmento"]
        else needed.copy()
    )
    baseline_ids = set()
    for start, _ in windows:
        prior = by_date.get(previous_day(start), {})
        baseline_ids.update(
            base.pk for segment, base in prior.items() if segment in required
        )
    load(baseline_ids)
    week, month, previous = [
        _period(start, end, today, required, by_date, counts, contents)
        for start, end in windows
    ]
    supplier_ids = current_suppliers | {
        supplier for day in week["days"] for supplier in day["counts"]
    }
    rows = []
    for pk in supplier_ids:
        supplier = suppliers.get(pk)
        daily = [
            {
                "added": day["counts"].get(pk, (0, 0))[0] if day["available"] else None,
                "removed": (
                    day["counts"].get(pk, (0, 0))[1] if day["available"] else None
                ),
                "reason": day["reason"],
            }
            for day in week["days"]
        ]
        rows.append(
            {
                "supplier": supplier,
                "name": supplier.display_name if supplier else "Sem fornecedor",
                "technician": technicians.get(pk, UNASSIGNED_TECHNICIAN),
                "days": daily,
                "added": (
                    sum(item["added"] for item in daily if item["added"] is not None)
                    if week["known"]
                    else None
                ),
                "removed": (
                    sum(
                        item["removed"] for item in daily if item["removed"] is not None
                    )
                    if week["known"]
                    else None
                ),
            }
        )
    rows.sort(
        key=lambda row: (
            search_text(row["name"]),
            row["supplier"].tax_id if row["supplier"] else "",
        )
    )
    data = {
        "fields": {
            key: sorted(
                values.values(),
                key=lambda item: (item["text"].casefold(), item["value"]),
            )
            for key, values in fields.items()
        },
        "links": sorted(links),
    }
    return {
        **operation_context_from_data(data, params),
        "week": week,
        "month": month,
        "month_weeks": _month_weeks(month["days"], today),
        "previous_month": previous,
        "weekly_rows": rows,
        "month_rows": [
            {
                "current": month["days"][index] if index < len(month["days"]) else None,
                "previous": (
                    previous["days"][index] if index < len(previous["days"]) else None
                ),
            }
            for index in range(max(len(month["days"]), len(previous["days"])))
        ],
        "required_segments": [SEGMENT_LABELS[segment] for segment in sorted(required)],
        "week_chart": {
            "labels": [day["date"].strftime("%d/%m") for day in week["days"]],
            "added": [day["added"] for day in week["days"]],
            "removed": [day["removed"] for day in week["days"]],
        },
    }

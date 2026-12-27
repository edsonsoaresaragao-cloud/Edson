"""Freeze the first confirmed RAC/GF source per local day for supplier evolution."""

from datetime import datetime, time, timedelta
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from django.db import transaction
from django.db.models import Count, F
from django.utils import timezone

from tracking.models import FirstDailySnapshot, FirstDailySnapshotItem
from vehicles.models import Region, Supplier
from .models import ImportJob


def first_job_for_day(job):
    day = timezone.localtime(job.confirmed_at).date()
    start = timezone.make_aware(datetime.combine(day, time.min))
    end = timezone.make_aware(datetime.combine(day + timedelta(days=1), time.min))
    return (
        ImportJob.objects.filter(
            state=ImportJob.State.DONE,
            segment=job.segment,
            confirmed_at__gte=start,
            confirmed_at__lt=end,
            confirmed_at__lte=timezone.now(),
        )
        .order_by("confirmed_at", "pk")
        .first()
    )


@transaction.atomic
def save_first_daily_bases(job, segments, attribution):
    first = first_job_for_day(job)
    if first is None or first.pk != job.pk:
        return 0
    day = timezone.localtime(job.confirmed_at).date()
    saved = 0
    for segment in segments:
        base, _ = FirstDailySnapshot.objects.get_or_create(
            snapshot_date=day,
            segment=segment,
            defaults={"source": job},
        )
        if base.source_id != job.pk:
            continue
        if base.attribution_captured and base.items.count() == base.stock:
            continue
        records = attribution.get(segment) if attribution is not None else None
        if records is None:
            continue
        base.items.all().delete()
        FirstDailySnapshotItem.objects.bulk_create(
            [
                FirstDailySnapshotItem(
                    snapshot=base, plate=plate, service_order=order, **values
                )
                for (plate, order), values in records.items()
            ],
            batch_size=1000,
        )
        base.stock = len(records)
        base.attribution_captured = True
        base.save(update_fields=["stock", "attribution_captured"])
        saved += 1
    return saved


def refresh_first_daily_bases():
    """Recover first files still archived; never substitute later uploads."""
    from .recovery import read_confirmed_job

    result = {"saved": 0, "unavailable": 0}
    regions = dict(Region.all_objects.values_list("code", "pk"))
    suppliers = dict(Supplier.all_objects.values_list("tax_id", "pk"))
    complete = set(
        FirstDailySnapshot.objects.filter(attribution_captured=True)
        .annotate(item_count=Count("items"))
        .filter(item_count=F("stock"))
        .values_list("source_id", "segment")
    )
    seen = set()
    jobs = ImportJob.objects.filter(
        state=ImportJob.State.DONE,
        segment__in=("GF", "RAC"),
        confirmed_at__lte=timezone.now(),
    )
    for job in (
        jobs.only("pk", "segment", "confirmed_at")
        .order_by("confirmed_at", "pk")
        .iterator(chunk_size=100)
    ):
        key = (timezone.localtime(job.confirmed_at).date(), job.segment)
        if key in seen:
            continue
        seen.add(key)
        declared = job.summary.get("segments")
        expected = (
            ["RAC"]
            if job.segment == "RAC"
            else (
                [value for value in declared if value in {"GF", "MEOO"}]
                if isinstance(declared, list)
                else ["GF", "MEOO"]
            )
        )
        if expected and all((job.pk, segment) in complete for segment in expected):
            continue
        try:
            data = read_confirmed_job(job)
            if isinstance(declared, list) and set(data["segments"]) != set(declared):
                raise ValueError(
                    "Segmentos diferentes da primeira importação confirmada."
                )
            total = sum(len(data["rows"][segment]) for segment in data["segments"])
            if "stock" in job.summary and total != job.summary["stock"]:
                raise ValueError(
                    "A primeira planilha não corresponde ao estoque confirmado."
                )
            attribution = {}
            for segment in data["segments"]:
                attribution[segment] = {}
                for identity, (region, tax) in data["rows"][segment].items():
                    if region not in regions or tax and tax not in suppliers:
                        raise ValueError(
                            "Atribuição da primeira planilha indisponível."
                        )
                    attribution[segment][identity] = {
                        "region_id": regions[region],
                        "supplier_id": suppliers.get(tax),
                    }
            result["saved"] += save_first_daily_bases(
                job, data["segments"], attribution
            )
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            EOFError,
            BadZipFile,
            ParseError,
        ):
            save_first_daily_bases(job, expected, None)
            result["unavailable"] += 1
    return result

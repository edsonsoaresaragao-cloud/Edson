"""Withdraw erroneous sources without deleting files or operational histories."""

from datetime import datetime, time, timedelta
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from accounts.roles import is_operafrota_admin
from audits.models import AuditEvent
from tracking.models import (
    DailySnapshot,
    DailySnapshotItem,
    DeliveryConfirmation,
    Episode,
    FirstDailySnapshot,
    Update,
)
from vehicles.models import Region
from .first_bases import save_first_daily_bases
from .models import ImportJob
from .recovery import read_confirmed_job
from .supplier_sync import SupplierResolver


def job_segments(job):
    if job.segment == "RAC":
        return {"RAC"}
    declared = job.summary.get("segments")
    return (
        {"GF", "MEOO"} & set(declared) if isinstance(declared, list) else {"GF", "MEOO"}
    )


def day_jobs(day, family):
    start = timezone.make_aware(datetime.combine(day, time.min))
    end = timezone.make_aware(datetime.combine(day + timedelta(days=1), time.min))
    return ImportJob.objects.filter(
        segment=family,
        confirmed_at__gte=start,
        confirmed_at__lt=end,
        confirmed_at__lte=timezone.now(),
    ).order_by("confirmed_at", "pk")


def recalculate_snapshots(segment, start):
    """Remove an invalid day's influence on subsequent daily differences too."""
    previous = (
        DailySnapshot.objects.filter(segment=segment, snapshot_date__lt=start)
        .order_by("-snapshot_date")
        .first()
    )
    previous_keys = (
        set(previous.items.values_list("plate", "service_order")) if previous else set()
    )
    for base in DailySnapshot.objects.filter(
        segment=segment, snapshot_date__gte=start
    ).order_by("snapshot_date"):
        keys = set(base.items.values_list("plate", "service_order"))
        if not base.attribution_captured or len(keys) != base.stock:
            previous_keys = keys
            continue
        DailySnapshot.objects.filter(pk=base.pk).update(
            entries=len(keys - previous_keys),
            exits=len(previous_keys - keys),
            unchanged=len(keys & previous_keys),
        )
        items = list(base.items.all())
        for item in items:
            item.classification = (
                "present"
                if (item.plate, item.service_order) in previous_keys
                else "new"
            )
        DailySnapshotItem.objects.bulk_update(
            items, ["classification"], batch_size=1000
        )
        previous_keys = keys


@transaction.atomic
def invalidate_imports(job_ids, *, actor, reason):
    if not is_operafrota_admin(actor):
        raise PermissionDenied
    reason = str(reason or "").strip()
    if not reason or len(reason) > 500:
        raise ValueError("Informe um motivo de até 500 caracteres.")
    ids = set(job_ids)
    if not ids or len(ids) > 100:
        raise ValueError("Selecione de 1 a 100 importações.")
    selected = list(
        ImportJob.objects.select_for_update().filter(pk__in=ids).order_by("pk")
    )
    if len(selected) != len(ids) or any(
        job.state not in (ImportJob.State.DONE, ImportJob.State.INVALIDATED)
        or not job.confirmed_at
        for job in selected
    ):
        raise ValueError("Selecione somente importações já confirmadas.")
    jobs = [job for job in selected if job.state == ImportJob.State.DONE]
    stats = {
        "invalidated": len(jobs),
        "hidden_episodes": 0,
        "restored_bases": 0,
        "unavailable_bases": 0,
    }
    if not jobs:
        return stats
    affected_ids = {job.pk for job in jobs}
    now = timezone.now()
    for job in jobs:
        job.state = ImportJob.State.INVALIDATED
        job.invalidated_at = now
        job.invalidated_by = actor
        job.invalidation_reason = reason
        job.save(
            update_fields=[
                "state",
                "invalidated_at",
                "invalidated_by",
                "invalidation_reason",
            ]
        )

    regions = dict(Region.all_objects.values_list("code", "pk"))
    suppliers = {tax: record[1] for tax, record in SupplierResolver().known.items()}
    cache = {}

    def source(job):
        if job.pk not in cache:
            try:
                data = read_confirmed_job(job)
                if set(data["segments"]) != job_segments(job) and isinstance(
                    job.summary.get("segments"), list
                ):
                    raise ValueError("Segmentos incompatíveis com a confirmação.")
                if (
                    "stock" in job.summary
                    and sum(len(data["rows"][seg]) for seg in data["segments"])
                    != job.summary["stock"]
                ):
                    raise ValueError("Estoque incompatível com a confirmação.")
                attribution = {}
                for segment in data["segments"]:
                    attribution[segment] = {}
                    for key, (region, tax) in data["rows"][segment].items():
                        if region not in regions or tax and tax not in suppliers:
                            raise ValueError("Atribuição histórica indisponível.")
                        attribution[segment][key] = {
                            "region_id": regions[region],
                            "supplier_id": suppliers.get(tax),
                        }
                cache[job.pk] = attribution
            except (
                OSError,
                ValueError,
                KeyError,
                TypeError,
                EOFError,
                BadZipFile,
                ParseError,
            ):
                cache[job.pk] = None
        return cache[job.pk]

    def segments_for(job):
        # Legacy jobs may not have recorded the actual segments. A valid
        # archived GF-only workbook must not shadow an earlier mixed file.
        if job.state == ImportJob.State.DONE and not isinstance(
            job.summary.get("segments"), list
        ):
            records = source(job)
            if records is not None:
                return set(records)
        return job_segments(job)

    # Hide only rows last synchronized by a withdrawn source. A replacement
    # already confirmed later, including a same-timestamp tie, stays visible.
    times = {job.confirmed_at for job in jobs}
    tied_valid = list(
        ImportJob.objects.filter(
            state=ImportJob.State.DONE, confirmed_at__in=times
        ).order_by("pk")
    )
    hidden = []
    for episode in Episode.objects.filter(
        bi_last_sync__in=times, bi_present=True, closed_at__isnull=True
    ).select_related("vehicle"):
        segment = episode.vehicle.segment
        if not any(
            job.confirmed_at == episode.bi_last_sync and segment in job_segments(job)
            for job in jobs
        ):
            continue
        key = (episode.vehicle.plate, episode.service_order)
        if any(
            job.confirmed_at == episode.bi_last_sync
            and job.pk
            > max(
                invalid.pk
                for invalid in jobs
                if invalid.confirmed_at == episode.bi_last_sync
                and segment in job_segments(invalid)
            )
            and (records := source(job)) is not None
            and key in records.get(segment, {})
            for job in tied_valid
        ):
            continue
        hidden.append(episode.pk)
    stats["hidden_episodes"] = Episode.objects.filter(pk__in=hidden).update(
        bi_present=False
    )

    days = {(timezone.localtime(job.confirmed_at).date(), job.segment) for job in jobs}
    starts = {}
    for day, family in sorted(days):
        candidates = list(
            day_jobs(day, family).filter(
                state__in=(ImportJob.State.DONE, ImportJob.State.INVALIDATED)
            )
        )
        valid = [job for job in candidates if job.state == ImportJob.State.DONE]
        changed = [
            job
            for job in jobs
            if timezone.localtime(job.confirmed_at).date() == day
            and job.segment == family
        ]
        segments = set().union(*(job_segments(job) for job in changed))
        FirstDailySnapshot.objects.filter(
            source_id__in=affected_ids, snapshot_date=day
        ).delete()
        if valid:
            first = valid[0]
            data = source(first)
            stats["restored_bases"] += save_first_daily_bases(
                first, data.keys() if data is not None else job_segments(first), data
            )
            stats["unavailable_bases"] += int(data is None)
        for segment in segments:
            # Previously withdrawn jobs cannot become the effective latest file.
            applicable = [
                job
                for job in candidates
                if (job.state == ImportJob.State.DONE or job.pk in affected_ids)
                and segment in segments_for(job)
            ]
            if not applicable or applicable[-1].pk not in affected_ids:
                continue
            starts[segment] = min(starts.get(segment, day), day)
            replacement = next(
                (job for job in reversed(valid) if segment in segments_for(job)), None
            )
            data = source(replacement) if replacement else None
            records = data.get(segment) if data is not None else None
            if records is None:
                DailySnapshot.objects.filter(
                    snapshot_date=day, segment=segment
                ).delete()
                stats["unavailable_bases"] += int(replacement is not None)
                continue
            base, _ = DailySnapshot.objects.update_or_create(
                snapshot_date=day,
                segment=segment,
                defaults={"stock": len(records), "attribution_captured": True},
            )
            base.items.all().delete()
            DailySnapshotItem.objects.bulk_create(
                [
                    DailySnapshotItem(
                        snapshot=base, plate=plate, service_order=order, **values
                    )
                    for (plate, order), values in records.items()
                ],
                batch_size=1000,
            )
            stats["restored_bases"] += 1
    for segment, start in starts.items():
        recalculate_snapshots(segment, start)

    # A withdrawn next-day check is no longer evidence for "Prorrogado".
    # Manual confirmations and every original history entry are retained.
    for delivery in (
        DeliveryConfirmation.objects.select_for_update()
        .filter(checked_import_id__in=affected_ids)
        .select_related("checked_import", "episode")
    ):
        invalid = delivery.checked_import
        before = {
            "checked_import": invalid.pk,
            "prorrogated_at": str(delivery.prorrogated_at),
            "resolved_at": str(delivery.resolved_at),
        }
        delivery.checked_import = None
        delivery.prorrogated_at = None
        if delivery.resolved_at == invalid.confirmed_at:
            delivery.resolved_at = None
        delivery.save(update_fields=["checked_import", "prorrogated_at", "resolved_at"])
        Update.objects.create(
            episode=delivery.episode,
            author=actor,
            origin=Update.Origin.ADMIN,
            comment=f"Verificação de entrega desconsiderada: a importação #{invalid.pk} ({invalid.original_name}) foi desconsiderada. Aguarda nova base válida.",
            changes={
                "invalidated_import": invalid.pk,
                "delivery_confirmation": delivery.pk,
            },
        )
        AuditEvent.log(
            actor,
            "invalidate_delivery_check",
            delivery.episode,
            before,
            {"import_job": invalid.pk},
        )

    for job in jobs:
        AuditEvent.log(
            actor,
            "invalidate_import",
            job,
            {"state": ImportJob.State.DONE},
            {
                "state": job.state,
                "reason": reason,
                "original_name": job.original_name,
                **stats,
            },
        )
    from suppliers.technician_links import reconcile_technician_links

    reconcile_technician_links(actor)
    return stats

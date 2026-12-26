"""Recover saved daily attribution from the original confirmed XLSX, never current ownership."""

from datetime import datetime, time, timedelta
from zipfile import BadZipFile
from xml.etree.ElementTree import ParseError

from django.db import transaction
from django.core.exceptions import ValidationError
from django.utils import timezone

from tracking.models import DailySnapshot, DailySnapshotItem, Episode
from vehicles.branches import activity_column, update_activity_branch
from vehicles.models import Region, Supplier
from .models import ImportJob
from .services import FIELDS, _actual_segment, _open, _tax, _val
from vehicles.validators import normalize_plate
from .vehicle_details import detail_columns, read_vehicle_details


def read_confirmed_job(job):
    if job.state != ImportJob.State.DONE or not job.confirmed_at:
        raise ValueError("A planilha ainda não foi confirmada.")
    wb, ws, header, index, missing = _open(job, job.summary.get("sheet"))
    try:
        if missing:
            raise ValueError("Cabeçalho incompatível.")
        fields = FIELDS[job.segment]
        branch_column = activity_column(index)
        vehicle_columns = detail_columns(index)
        ignored = {error.get("row") for error in job.summary.get("errors", [])}
        rows = {"GF": {}, "MEOO": {}, "RAC": {}}
        branches = {}
        vehicle_details = {"GF": {}, "MEOO": {}, "RAC": {}}
        for number, row in enumerate(
            ws.iter_rows(min_row=header + 1, values_only=True), header + 1
        ):
            if number in ignored:
                continue
            try:
                plate = normalize_plate(str(_val(row, index, fields["plate"])))
            except (ValidationError, ValueError, TypeError):
                continue
            order = str(_val(row, index, fields["ss"])).strip()
            if not order:
                continue
            segment = _actual_segment(job.segment, row, index)
            region = str(_val(row, index, fields["region"])).strip() or "SEM-DISTRITO"
            tax = _tax(_val(row, index, fields["tax"]))
            if tax == "00000000000000":
                tax = ""
            rows[segment][plate, order] = (region, tax)
            vehicle_details[segment][plate, order] = read_vehicle_details(
                row, vehicle_columns
            )
            if branch_column and tax:
                branch = str(_val(row, index, branch_column)).strip()
                if branch:
                    branches[tax] = branch
        segments = (
            ["RAC"]
            if job.segment == "RAC"
            else (["GF", "MEOO"] if rows["MEOO"] else ["GF"])
        )
        return {
            "rows": rows,
            "branches": branches,
            "segments": segments,
            "vehicle_details": vehicle_details,
        }
    finally:
        wb.close()


@transaction.atomic
def restore_attribution(snapshot, records):
    snapshot = DailySnapshot.objects.select_for_update().get(pk=snapshot.pk)
    if snapshot.attribution_captured:
        return False
    existing = {(item.plate, item.service_order): item for item in snapshot.items.all()}
    if len(records) != snapshot.stock or not existing.keys() <= records.keys():
        raise ValueError("A planilha não corresponde às placas da base salva.")
    regions = dict(Region.all_objects.values_list("code", "pk"))
    suppliers = dict(Supplier.all_objects.values_list("tax_id", "pk"))
    if any(
        region not in regions or tax and tax not in suppliers
        for region, tax in records.values()
    ):
        raise ValueError("Atribuição histórica indisponível.")
    added = []
    for (plate, order), (region, tax) in records.items():
        item = existing.get((plate, order))
        if item is None:
            item = DailySnapshotItem(
                snapshot=snapshot, plate=plate, service_order=order
            )
            added.append(item)
        item.region_id = regions[region]
        item.supplier_id = suppliers.get(tax)
    DailySnapshotItem.objects.bulk_update(existing.values(), ["region", "supplier"])
    DailySnapshotItem.objects.bulk_create(added)
    snapshot.attribution_captured = True
    snapshot.save(update_fields=["attribution_captured"])
    return True


@transaction.atomic
def refresh_active_vehicle_details(job, data):
    models = {}
    for segment in data["segments"]:
        for (plate, _), details in data["vehicle_details"][segment].items():
            if details["model"]:
                models[segment, plate] = details["model"]
    updated = 0
    episodes = Episode.objects.filter(
        bi_present=True,
        closed_at__isnull=True,
        bi_last_sync=job.confirmed_at,
        vehicle__segment__in=data["segments"],
        vehicle__is_deleted=False,
    ).select_related("vehicle", "region", "supplier")
    for episode in episodes:
        segment = episode.vehicle.segment
        key = (episode.vehicle.plate, episode.service_order)
        source = data["rows"][segment].get(key)
        if source != (
            episode.region.code,
            episode.supplier.tax_id if episode.supplier else "",
        ):
            continue
        details = data["vehicle_details"][segment][key]
        fields = [
            name
            for name in (
                "bi_vehicle_status",
                "bi_tow",
                "bi_primary_stage",
                "bi_secondary_stage",
            )
            if getattr(episode, name) != details[name]
        ]
        for name in fields:
            setattr(episode, name, details[name])
        if fields:
            episode.save(update_fields=fields)
        model = models.get((segment, episode.vehicle.plate))
        model_changed = bool(model and model != episode.vehicle.model)
        if model_changed:
            episode.vehicle.model = model
            episode.vehicle.save(update_fields=["model", "updated_at"])
        updated += int(bool(fields) or model_changed)
    return updated


def refresh_saved_bases():
    now = timezone.now()
    today = timezone.localdate()
    result = {"restored": 0, "branches": 0, "unavailable": 0, "vehicle_details": 0}
    cache = {}

    def read(job):
        if job.pk not in cache:
            try:
                cache[job.pk] = read_confirmed_job(job)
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

    confirmed = ImportJob.objects.filter(
        state=ImportJob.State.DONE, confirmed_at__lte=now
    ).order_by("-confirmed_at", "-pk")
    # Subscription may remain in an earlier mixed file after a GF-only upload.
    jobs = [confirmed.filter(segment=family).first() for family in ("GF", "RAC")]
    subscription = (
        DailySnapshot.objects.filter(segment="MEOO", snapshot_date__lte=today)
        .order_by("-snapshot_date")
        .first()
    )
    if subscription:
        start = timezone.make_aware(
            datetime.combine(subscription.snapshot_date, time.min)
        )
        end = timezone.make_aware(
            datetime.combine(subscription.snapshot_date + timedelta(days=1), time.min)
        )
        for job in confirmed.filter(
            segment="GF", confirmed_at__gte=start, confirmed_at__lt=end
        ):
            declared = job.summary.get("segments")
            if isinstance(declared, list) and "MEOO" not in declared:
                continue
            data = read(job)
            if data is None:
                break
            if "MEOO" in data["segments"]:
                jobs.append(job)
                break
    jobs = {job.pk: job for job in jobs if job}
    for job in sorted(jobs.values(), key=lambda job: (job.confirmed_at, job.pk)):
        data = read(job)
        if data is None:
            continue
        result["vehicle_details"] += refresh_active_vehicle_details(job, data)
        for supplier in Supplier.objects.filter(tax_id__in=data["branches"]):
            result["branches"] += int(
                update_activity_branch(
                    supplier, data["branches"][supplier.tax_id], job.confirmed_at
                )
            )

    for segment in ("GF", "MEOO", "RAC"):
        for snapshot in DailySnapshot.objects.filter(
            segment=segment, snapshot_date__lte=today
        ).order_by("-snapshot_date")[:2]:
            if snapshot.attribution_captured:
                continue
            day = snapshot.snapshot_date
            start = timezone.make_aware(datetime.combine(day, time.min))
            end = timezone.make_aware(
                datetime.combine(day + timedelta(days=1), time.min)
            )
            candidates = confirmed.filter(
                segment="RAC" if segment == "RAC" else "GF",
                confirmed_at__gte=start,
                confirmed_at__lt=end,
            )
            restored = False
            for job in candidates:
                declared = job.summary.get("segments")
                if isinstance(declared, list) and segment not in declared:
                    continue
                data = read(job)
                if data is None:
                    break
                if segment not in data["segments"]:
                    continue
                try:
                    restored = restore_attribution(snapshot, data["rows"][segment])
                except ValueError:
                    pass
                # A different earlier file cannot stand in for the last applicable upload.
                break
            result["restored"] += int(restored)
            result["unavailable"] += int(not restored)
    return result

from io import BytesIO
from datetime import datetime, timedelta
from openpyxl import load_workbook
from openpyxl.utils.datetime import from_excel
from django.db import transaction
from django.utils import timezone
from vehicles.validators import normalize_plate
from vehicles.segments import normalize_segment, segment_label
from vehicles.branches import activity_column, update_activity_branch
from vehicles.models import Vehicle, Region, Supplier
from tracking.models import Episode, Stage, Status, DailySnapshot, DailySnapshotItem
from .vehicle_details import (
    IMPORTED_DETAIL_FIELDS,
    detail_columns,
    read_vehicle_details,
)
from .first_bases import save_first_daily_bases
from tracking.deliveries import reconcile_deliveries

FIELDS = {
    "GF": {
        "plate": "Placa",
        "ss": "SS",
        "region": "Distrital",
        "stage": "Etapa Primária",
        "days": "Tempo Parado (dias)",
        "supplier": "Nome Fornecedor",
        "tax": "CNPJ Fornecedor",
        "service": "Serviço",
        "model": "Modelo",
        "city": "Cidade",
    },
    "RAC": {
        "plate": "Placa",
        "ss": "SS",
        "region": "Distrito",
        "stage": "Etapa Primária",
        "days": "Tempo na Situação (Dias)",
        "supplier": "Fornecedor",
        "tax": "CNPJ Fornecedor",
        "service": "Serviço",
        "model": "Modelo",
        "city": "Cidade",
    },
}


def _sheet(wb, requested, segment):
    if requested:
        if requested not in wb.sheetnames:
            raise ValueError("Aba informada não existe no Excel.")
        return wb[requested]
    required = set(FIELDS[segment].values())
    for ws in wb.worksheets:
        for row in ws.iter_rows(
            min_row=1, max_row=min(15, ws.max_row), values_only=True
        ):
            headers = {str(x or "").strip() for x in row}
            if {"Placa", "SS", FIELDS[segment]["region"]}.issubset(headers):
                return ws
    return wb.worksheets[0]


def _header(ws, segment):
    for rowno, row in enumerate(
        ws.iter_rows(min_row=1, max_row=min(15, ws.max_row), values_only=True), 1
    ):
        headers = [str(x or "").strip() for x in row]
        if {"Placa", "SS", FIELDS[segment]["region"]}.issubset(headers):
            missing = [
                v
                for k, v in FIELDS[segment].items()
                if k in ("plate", "ss", "region", "stage", "days") and v not in headers
            ]
            return rowno, dict(zip(headers, range(len(headers)))), missing
    return None, {}, ["Placa", "SS", FIELDS[segment]["region"]]


def _val(row, idx, key, default=""):
    i = idx.get(key)
    return default if i is None or i >= len(row) or row[i] is None else row[i]


def _actual_segment(segment, row, idx):
    if segment == "GF" and normalize_segment(_val(row, idx, "Segmento")) == "MEOO":
        return "MEOO"
    return segment


def _int(value):
    try:
        return max(0, int(float(value)))
    except (ValueError, TypeError):
        return 0


def _tax(value):
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    digits = "".join(c for c in str(value or "") if c.isdigit())
    return digits.zfill(14)[-14:] if digits else ""


def _date(value):
    if isinstance(value, datetime):
        return timezone.make_aware(value) if timezone.is_naive(value) else value
    if isinstance(value, (float, int)):
        try:
            return timezone.make_aware(from_excel(value))
        except (ValueError, OverflowError):
            return None
    return None


def _open(job, sheet):
    job.stored_file.open("rb")
    try:
        data = job.stored_file.read()
    finally:
        job.stored_file.close()
    wb = load_workbook(BytesIO(data), read_only=True, data_only=True)
    segment = job.segment
    ws = _sheet(wb, sheet, segment)
    header, idx, missing = _header(ws, segment)
    return wb, ws, header, idx, missing


def preview(job, sheet=None):
    wb, ws, header, idx, missing = _open(job, sheet)
    try:
        result = {
            "segment": job.segment,
            "sheet": ws.title,
            "header_row": header,
            "headers": list(idx),
            "missing": missing,
            "rows": [],
            "issues": [],
            "total": 0,
        }
        if missing:
            return result
        m = FIELDS[job.segment]
        for number, row in enumerate(
            ws.iter_rows(min_row=header + 1, values_only=True), header + 1
        ):
            if not _val(row, idx, m["plate"]):
                continue
            result["total"] += 1
            try:
                plate = normalize_plate(str(_val(row, idx, m["plate"])))
            except Exception as exc:
                result["issues"].append({"row": number, "message": str(exc)})
                continue
            if not str(_val(row, idx, m["ss"])).strip():
                result["issues"].append({"row": number, "message": "SS vazia"})
                continue
            if len(result["rows"]) < 100:
                result["rows"].append(
                    {
                        "row": number,
                        "plate": plate,
                        "ss": str(_val(row, idx, m["ss"])).strip(),
                        "segment": _actual_segment(job.segment, row, idx),
                        "segment_label": segment_label(
                            _actual_segment(job.segment, row, idx)
                        ),
                        "region": str(_val(row, idx, m["region"])),
                        "stage": str(_val(row, idx, m["stage"])),
                        "supplier": str(_val(row, idx, m["supplier"])),
                        "idle_days": _int(_val(row, idx, m["days"])),
                    }
                )
        return result
    finally:
        wb.close()


@transaction.atomic
def confirm(job, sheet, user):
    wb, ws, header, idx, missing = _open(job, sheet)
    try:
        if missing:
            raise ValueError("Colunas obrigatórias ausentes: " + ", ".join(missing))
        segment = job.segment
        m = FIELDS[segment]
        branch_column = activity_column(idx)
        vehicle_columns = detail_columns(idx)
        now = timezone.now()
        today = timezone.localdate()
        # GF files may include MEOO; keep each source segment independent.
        current = {"GF": set(), "MEOO": set(), "RAC": set()}
        attribution = {segment: {} for segment in current}
        imported = updated = ignored = 0
        errors = []
        for number, row in enumerate(
            ws.iter_rows(min_row=header + 1, values_only=True), header + 1
        ):
            if not _val(row, idx, m["plate"]):
                continue
            try:
                plate = normalize_plate(str(_val(row, idx, m["plate"])))
                ss = str(_val(row, idx, m["ss"])).strip()
                if not ss:
                    raise ValueError("SS vazia")
                actual = _actual_segment(segment, row, idx)
                details = read_vehicle_details(row, vehicle_columns)
                key = (plate, ss)
                vehicle, _ = Vehicle.objects.get_or_create(
                    plate=plate,
                    defaults={
                        "segment": actual,
                        "model": details["model"],
                    },
                )
                # The vehicle has a unique plate; its current segment is refreshed on import.
                if vehicle.segment != actual:
                    if (
                        Episode.objects.filter(
                            vehicle=vehicle, closed_at__isnull=True, is_deleted=False
                        )
                        .exclude(service_order=ss)
                        .exists()
                    ):
                        raise ValueError(
                            "Placa já possui episódio ativo em outro segmento; revisar antes de transferir."
                        )
                    vehicle.segment = actual
                    vehicle.save(update_fields=["segment", "updated_at"])
                if details["model"] and vehicle.model != details["model"]:
                    vehicle.model = details["model"]
                    vehicle.save(update_fields=["model", "updated_at"])
                region_code = str(_val(row, idx, m["region"])).strip() or "SEM-DISTRITO"
                region, _ = Region.objects.get_or_create(
                    code=region_code, defaults={"name": region_code}
                )
                tax = _tax(_val(row, idx, m["tax"]))
                supplier = None
                if tax and tax != "00000000000000":
                    name = str(_val(row, idx, m["supplier"])).strip() or tax
                    supplier, _ = Supplier.objects.get_or_create(
                        tax_id=tax,
                        defaults={
                            "legal_name": name[:180],
                            "display_name": name[:140],
                            "region": region,
                            "city": str(_val(row, idx, m["city"]))[:100],
                        },
                    )
                    # Preserve network owner, manually assigned owner and existing supplier identity.
                    if branch_column:
                        update_activity_branch(
                            supplier, str(_val(row, idx, branch_column)), now
                        )
                stage_name = str(_val(row, idx, m["stage"])).strip() or "SEM ETAPA"
                stage, _ = Stage.objects.get_or_create(name=stage_name[:100])
                status, _ = Status.objects.get_or_create(
                    name=stage_name[:100], defaults={"stage": stage}
                )
                days = _int(_val(row, idx, m["days"]))
                defaults = {
                    "region": region,
                    "supplier": supplier,
                    "stage": stage,
                    "status": status,
                    "entry_at": now - timedelta(days=days),
                    "created_by": user,
                }
                episode, created = Episode.objects.get_or_create(
                    vehicle=vehicle,
                    service_order=ss,
                    closed_at__isnull=True,
                    defaults=defaults,
                )
                episode.bi_idle_days = days
                episode.bi_last_sync = now
                episode.bi_present = True
                for field in IMPORTED_DETAIL_FIELDS:
                    setattr(episode, field, details[field])
                episode.region = region
                episode.supplier = supplier
                episode.stage = stage
                episode.status = status
                episode.main_service = str(_val(row, idx, m["service"]))[:100]
                if segment == "RAC":
                    episode.segment_detail = str(_val(row, idx, "Grupo RAC"))[:80]
                    episode.expected_at = (
                        _date(_val(row, idx, "Previsão Conclusão Serviço"))
                        or episode.expected_at
                    )
                else:
                    episode.segment_detail = str(_val(row, idx, "Segmento Detalhado"))[
                        :80
                    ]
                episode.save()
                current[actual].add(key)
                attribution[actual][key] = {
                    "region_id": region.pk,
                    "supplier_id": supplier.pk if supplier else None,
                }
                imported += int(created)
                updated += int(not created)
            except Exception as exc:
                ignored += 1
                errors.append({"row": number, "message": str(exc)[:300]})
        if not sum(len(x) for x in current.values()):
            raise ValueError("Nenhuma placa válida encontrada. Importação cancelada.")
        segments = (
            ["RAC"]
            if segment == "RAC"
            else (["GF", "MEOO"] if current["MEOO"] else ["GF"])
        )
        total_stock = entries = exits = unchanged = 0
        for seg in segments:
            keys = current[seg]
            previous = (
                DailySnapshot.objects.filter(segment=seg, snapshot_date__lt=today)
                .order_by("-snapshot_date")
                .first()
            )
            previous_keys = (
                set(previous.items.values_list("plate", "service_order"))
                if previous
                else set()
            )
            snap, _ = DailySnapshot.objects.update_or_create(
                snapshot_date=today,
                segment=seg,
                defaults={
                    "stock": len(keys),
                    "entries": len(keys - previous_keys),
                    "exits": len(previous_keys - keys),
                    "unchanged": len(keys & previous_keys),
                    "attribution_captured": True,
                },
            )
            snap.items.all().delete()
            DailySnapshotItem.objects.bulk_create(
                [
                    DailySnapshotItem(
                        snapshot=snap,
                        plate=p,
                        service_order=ss,
                        **attribution[seg][p, ss],
                        classification=(
                            "new" if (p, ss) not in previous_keys else "present"
                        ),
                    )
                    for p, ss in keys
                ]
            )
            total_stock += len(keys)
            entries += len(keys - previous_keys)
            exits += len(previous_keys - keys)
            unchanged += len(keys & previous_keys)
            for ep in (
                Episode.objects.filter(
                    vehicle__segment=seg,
                    closed_at__isnull=True,
                    is_deleted=False,
                    bi_present=True,
                )
                .select_related("vehicle")
                .iterator()
            ):
                if (ep.vehicle.plate, ep.service_order) not in keys:
                    ep.bi_present = False
                    ep.save(update_fields=["bi_present", "updated_at"])
        job.state = "done"
        job.confirmed_at = now
        job.summary = {
            "segment": segment,
            "segments": segments,
            "imported": imported,
            "updated": updated,
            "ignored": ignored,
            "errors": errors,
            "stock": total_stock,
            "entries": entries,
            "exits": exits,
            "unchanged": unchanged,
            "sheet": ws.title,
        }
        job.save()
        save_first_daily_bases(job, segments, attribution)
        reconcile_deliveries(job, segments, current)
        return job.summary
    finally:
        wb.close()

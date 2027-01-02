"""Register daily workbook suppliers by CNPJ and preserve confirmed references."""

import re

from django.db import transaction

from audits.models import AuditEvent
from suppliers.models import SupplierImportSource
from suppliers.technician_directory import (
    MISSING_NAMES,
    clean_name,
    name_key,
    sync_technicians,
)
from vehicles.filtering import search_text, complete_tax_id
from vehicles.models import Supplier
from vehicles.tax_ids import normalize_tax_id

OPTIONAL_COLUMNS = {
    "technician": (
        "tecnico",
        "tecnicoresponsavel",
        "nomedotecnico",
        "responsavelfornecedor",
        "responsaveldaoficina",
        "responsaveldofornecedor",
    ),
    "state": ("uf", "uffornecedor", "ufdofornecedor", "estado", "estadofornecedor"),
    "city": ("cidadefornecedor", "cidadedofornecedor", "municipiofornecedor", "cidade"),
}


def supplier_columns(index):
    normalized = {
        re.sub(r"[^a-z0-9]", "", search_text(str(column))): column for column in index
    }
    return {
        key: next((normalized[alias] for alias in aliases if alias in normalized), None)
        for key, aliases in OPTIONAL_COLUMNS.items()
    }


class SupplierResolver:
    def __init__(self):
        # Prefer an active canonical record; masked legacy CNPJs are reused, not copied.
        self.known = {}
        for supplier in Supplier.all_objects.only("pk", "tax_id", "is_deleted"):
            tax = complete_tax_id(supplier.tax_id)
            if not tax or not int(tax):
                continue
            score = (supplier.is_deleted, supplier.tax_id != tax, supplier.pk)
            if tax not in self.known or score < self.known[tax][0]:
                self.known[tax] = score, supplier.pk

    def resolve(self, tax, defaults):
        if tax in self.known:
            supplier = Supplier.all_objects.get(pk=self.known[tax][1])
            if supplier.is_deleted:
                raise ValueError(
                    "CNPJ já cadastrado em fornecedor arquivado. Confira o cadastro antes de importar esta linha."
                )
            return supplier, False
        return Supplier.objects.get_or_create(tax_id=tax, defaults=defaults)

    def remember(self, tax, supplier):
        self.known[tax] = (False, supplier.tax_id != tax, supplier.pk), supplier.pk


class SupplierRecords:
    def __init__(self):
        self.records = {}

    def add(
        self,
        *,
        supplier,
        created,
        row_number,
        name,
        region,
        city,
        state,
        branch,
        raw_technician
    ):
        record = self.records.setdefault(
            supplier.pk,
            {
                "created": False,
                "rows": [],
                "name": "",
                "city": "",
                "state": "",
                "branch": "",
                "regions": {},
                "technicians": {},
            },
        )
        record["created"] |= created
        record["rows"].append(row_number)
        for key, value, limit in (
            ("name", name, 180),
            ("city", city, 100),
            ("state", state, 2),
            ("branch", branch, 100),
        ):
            placeholder_name = key == "name" and normalize_tax_id(
                record[key]
            ) == normalize_tax_id(supplier.tax_id)
            if (not record[key] or placeholder_name) and clean_name(value):
                record[key] = clean_name(value)[:limit]
        record["regions"][region.pk] = region.code
        for spelling in re.split(r"[/;]", str(raw_technician or "")):
            name = clean_name(spelling)
            if 2 <= len(name) <= 150 and name_key(name) not in MISSING_NAMES:
                identity = name_key(name), region.code, spelling
                record["technicians"][identity] = {
                    "name": name,
                    "spelling": spelling,
                    "nde": region.code,
                }


@transaction.atomic
def save_supplier_sources(job, sheet, records, actor):
    stats = {
        "suppliers_created": 0,
        "suppliers_completed": 0,
        "supplier_sources": 0,
        "suppliers_pending_technician": 0,
    }
    for pk, record in records.records.items():
        supplier = Supplier.all_objects.select_for_update().get(pk=pk)
        existing = (
            SupplierImportSource.objects.select_for_update()
            .filter(supplier=supplier)
            .first()
        )
        if existing and (existing.observed_at, existing.import_job_id) > (
            job.confirmed_at,
            job.pk,
        ):
            continue
        candidates = list(record["technicians"].values())
        names = {name_key(c["name"]): c["name"] for c in candidates}
        single_name = next(iter(names.values())) if len(names) == 1 else ""
        values = {
            "import_job": job,
            "observed_at": job.confirmed_at,
            "sheet": sheet,
            "row_numbers": record["rows"],
            "display_name": record["name"],
            "city": record["city"],
            "state": record["state"].upper(),
            "districts": sorted(set(record["regions"].values())),
            "activity_branch": record["branch"],
            "technician_name": single_name,
            "technician_candidates": candidates,
        }
        SupplierImportSource.objects.update_or_create(
            supplier=supplier, defaults=values
        )
        # Fill absent identity only. Names, manual owners, references and portfolios remain authoritative.
        fields = []
        if not supplier.display_name.strip() or normalize_tax_id(
            supplier.display_name
        ) == normalize_tax_id(supplier.tax_id):
            if record["name"]:
                supplier.display_name = record["name"][:140]
                fields.append("display_name")
        if not supplier.legal_name.strip() or normalize_tax_id(
            supplier.legal_name
        ) == normalize_tax_id(supplier.tax_id):
            if record["name"]:
                supplier.legal_name = record["name"]
                fields.append("legal_name")
        for field in ("city", "state"):
            if not getattr(supplier, field).strip() and values[field]:
                setattr(supplier, field, values[field])
                fields.append(field)
        if record["created"] and len(record["regions"]) > 1:
            supplier.region = None
            fields.append("region")
        elif supplier.region_id is None and len(record["regions"]) == 1:
            supplier.region_id = next(iter(record["regions"]))
            fields.append("region")
        if fields:
            supplier.save(update_fields=[*set(fields), "updated_at"])
        stats["suppliers_created"] += int(record["created"])
        stats["suppliers_completed"] += int(bool(fields) and not record["created"])
        stats["supplier_sources"] += 1
        stats["suppliers_pending_technician"] += int(not single_name)
        if record["created"]:
            AuditEvent.log(
                actor,
                "supplier.import.create",
                supplier,
                after={
                    "cnpj": supplier.tax_id,
                    "job_id": job.pk,
                    "file": job.original_name,
                    "sheet": sheet,
                    "rows": record["rows"],
                    "technicians": candidates,
                    "original_records_preserved": True,
                    "portfolios_unchanged": True,
                },
            )
    stats["technicians_created"] = (
        sync_technicians() if stats["supplier_sources"] else 0
    )
    from suppliers.technician_links import reconcile_technician_links

    stats["technician_links"] = reconcile_technician_links(actor)
    AuditEvent.log(
        actor,
        "supplier.import.sync",
        job,
        after={**stats, "portfolios_unchanged": True},
    )
    return stats

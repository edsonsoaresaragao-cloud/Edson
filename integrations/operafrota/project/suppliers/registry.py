"""One reference per normalized CNPJ; original suppliers and imports remain intact."""

from collections import defaultdict
from dataclasses import dataclass, field
import hashlib
import json
import re

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import Http404

from accounts.roles import is_operafrota_admin
from audits.models import AuditEvent
from corporate_access.security import is_verified
from vehicles.filtering import complete_tax_id
from vehicles.models import Supplier
from .models import NPSImportBatch, SupplierTechnicianReference, Technician
from .technician_directory import clean_name, name_key, nde_regions, directory_revision

STATES = {
    "unique": "Técnico único",
    "linked": "Definido no cadastro",
    "reviewed": "Revisado nesta base",
    "automatic": "Vinculado ao cadastro por NDE",
    "unmatched": "Nome sem correspondência no cadastro",
    "conflict": "Divergência entre fontes",
    "missing": "Sem técnico informado",
    "default": "Nome padrão — validar",
    "stale": "Fontes alteradas — revisar",
    "inactive": "Usuário vinculado inativo",
    "invalid": "CNPJ inválido — conferir",
}
PENDING_STATES = {
    "conflict",
    "missing",
    "default",
    "stale",
    "inactive",
    "invalid",
    "unmatched",
}


def _digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


@dataclass
class RegistryRow:
    tax_id: str
    name: str
    member_ids: tuple
    sources: list
    candidates: list
    fingerprint: str
    revision: str
    reference: object
    state: str
    technician: str
    origin: str
    aliases: int
    archived: bool
    regions: list
    reviewable: bool
    registrations: list = field(default_factory=list)

    @property
    def status_label(self):
        return STATES[self.state]

    @property
    def pending(self):
        return self.state in PENDING_STATES

    @property
    def tax_display(self):
        t = self.tax_id
        return f"{t[:2]}.{t[2:5]}.{t[5:8]}/{t[8:12]}-{t[12:]}" if self.reviewable else t


def _group_row(tax_id, members, reference, latest_batch_id):
    sources = []
    registrations = []
    normalized_tax = complete_tax_id(tax_id)
    reviewable = bool(normalized_tax and int(normalized_tax))

    def add(
        supplier,
        value,
        kind,
        label,
        *,
        active=True,
        manual=False,
        owner_id=None,
        file="",
        seen_at=None,
        considered=True,
        nde=None,
    ):
        parts = (
            [str(value or "")]
            if kind == "owner"
            else re.split(r"[/;]", str(value or ""))
        )
        for part in parts:
            name = clean_name(part)
            key = name_key(name)
            if key in {
                "",
                "-",
                "sem responsavel",
                "sem tecnico",
                "nao informado",
                "nao informada",
            }:
                continue
            sources.append(
                {
                    "supplier_id": supplier.pk,
                    "kind": kind,
                    "label": label,
                    "name": name,
                    "raw": str(value),
                    "spelling": part,
                    "key": key,
                    "active": active,
                    "manual": manual,
                    "owner_id": owner_id,
                    "file": file,
                    "seen_at": seen_at,
                    "considered": considered,
                    "nde": (
                        nde
                        if nde is not None
                        else (supplier.region.code if supplier.region_id else "")
                    ),
                }
            )

    for supplier in members:
        if supplier.owner_id:
            owner = supplier.owner
            add(
                supplier,
                owner.get_full_name().strip() or owner.username,
                "owner",
                "Responsável vinculado"
                + (" manualmente" if supplier.owner_manual else ""),
                active=owner.is_active,
                manual=supplier.owner_manual,
                owner_id=owner.pk,
            )
        add(
            supplier,
            supplier.owner_source_name,
            "network",
            "Nome importado da rede/cadastro",
            seen_at=supplier.last_network_sync,
        )
        catalog = getattr(supplier, "nps_catalog", None)
        if catalog:
            current = (
                latest_batch_id is not None
                and catalog.import_batch_id == latest_batch_id
            )
            add(
                supplier,
                catalog.owner_name,
                "nps",
                (
                    "Último arquivo NPS"
                    if current
                    else "NPS anterior/legado (informativo)"
                ),
                file=catalog.source_name,
                seen_at=catalog.imported_at,
                considered=current,
                nde=catalog.district,
            )
        daily = getattr(supplier, "import_source", None)
        if daily and daily.import_job.state == "done" and daily.import_job.confirmed_at:
            registrations.append(daily)
            for candidate in daily.technician_candidates:
                add(
                    supplier,
                    candidate["spelling"],
                    "daily",
                    f"Importar planilha · {daily.import_job.segment}",
                    file=daily.import_job.original_name,
                    seen_at=daily.observed_at,
                    nde=candidate.get("nde", ""),
                )

    grouped = defaultdict(list)
    for source in sources:
        grouped[source["key"]].append(source)
    candidates = [
        {
            "key": key,
            "name": items[0]["name"],
            "sources": items,
            "considered": any(item["considered"] for item in items),
        }
        for key, items in sorted(grouped.items())
    ]
    aliases = sum(
        max(0, len({s["spelling"] for s in c["sources"]}) - 1) for c in candidates
    )
    facts = [
        {
            key: source[key]
            for key in (
                "supplier_id",
                "kind",
                "key",
                "active",
                "manual",
                "owner_id",
                "considered",
            )
        }
        for source in sources
    ]
    facts = [
        json.loads(item)
        for item in sorted({json.dumps(value, sort_keys=True) for value in facts})
    ]
    fingerprint = _digest(
        {"tax_id": tax_id, "members": sorted(m.pk for m in members), "sources": facts}
    )
    revision = _digest(
        {
            "sources": fingerprint,
            "review": (
                None
                if reference is None
                else {
                    "id": reference.pk,
                    "name": reference.technician_name,
                    "reason": reference.reason,
                    "by": reference.reviewed_by_id,
                    "at": reference.reviewed_at.isoformat(),
                    "technician_id": reference.technician_id,
                    "directory_version": (
                        reference.technician.updated_at.isoformat()
                        if reference.technician_id
                        else None
                    ),
                    "automatic": reference.automatically_linked,
                }
            ),
        }
    )
    technician, origin, state = "", "Revisão necessária", "missing"
    active_owners = [s for s in sources if s["kind"] == "owner" and s["active"]]
    manual_owners = [s for s in active_owners if s["manual"]]
    authoritative = manual_owners or active_owners
    names = [c for c in candidates if c["considered"]]
    distinct_owner_ids = {s["owner_id"] for s in authoritative}
    if not reviewable:
        state = "invalid"
    elif reference and (reference.technician_id or not reference.automatically_linked):
        if reference.technician_id:
            technician = reference.technician.name
            origin = f"Base única · {reference.technician.origin_region.code}"
            if reference.automatically_linked:
                origin += " · vínculo automático ao cadastro"
            state = (
                "stale"
                if reference.source_fingerprint != fingerprint
                else "automatic" if reference.automatically_linked else "reviewed"
            )
        elif reference.source_fingerprint != fingerprint:
            state = "stale"
        else:
            state, technician, origin = (
                "reviewed",
                reference.technician_name,
                "Revisão do administrador nesta base",
            )
    elif reference and reference.automatically_linked:
        named = [c for c in names if any(s["kind"] != "owner" for s in c["sources"])]
        if len(named) > 1:
            state = "conflict"
        elif named and named[0]["key"] == name_key("Giancarlo Nunes"):
            state = "default"
        else:
            state = "unmatched" if names else "missing"
    elif len(distinct_owner_ids) > 1:
        state = "conflict"
    elif authoritative:
        state, technician, origin = (
            "linked",
            authoritative[0]["name"],
            authoritative[0]["label"],
        )
    elif any(s["kind"] == "owner" and not s["active"] for s in sources):
        state = "inactive"
    elif len(names) > 1:
        state = "conflict"
    elif names:
        if names[0]["key"] == name_key("Giancarlo Nunes"):
            state = "default"
        else:
            state, technician, origin = (
                "unique",
                names[0]["name"],
                names[0]["sources"][0]["label"],
            )
    label = next(
        (
            clean_name(m.display_name) or clean_name(m.legal_name)
            for m in members
            if clean_name(m.display_name) or clean_name(m.legal_name)
        ),
        tax_id,
    )
    return RegistryRow(
        tax_id,
        label,
        tuple(m.pk for m in members),
        sources,
        candidates,
        fingerprint,
        revision,
        reference,
        state,
        technician,
        origin,
        aliases,
        all(m.is_deleted for m in members),
        sorted(
            {m.region.code for m in members if m.region_id}
            | {code for source in registrations for code in source.districts}
        ),
        reviewable,
        registrations,
    )


def registry_rows():
    batch_id = NPSImportBatch.objects.values_list("pk", flat=True).first()
    references = {
        r.tax_id: r
        for r in SupplierTechnicianReference.objects.select_related(
            "reviewed_by", "technician__origin_region"
        ).only(
            "id",
            "automatically_linked",
            "tax_id",
            "technician_name",
            "reason",
            "source_fingerprint",
            "reviewed_at",
            "reviewed_by_id",
            "reviewed_by__id",
            "reviewed_by__first_name",
            "reviewed_by__last_name",
            "reviewed_by__username",
            "technician_id",
            "technician__id",
            "technician__name",
            "technician__updated_at",
            "technician__origin_region_id",
            "technician__origin_region__id",
            "technician__origin_region__code",
        )
    }
    groups = defaultdict(list)
    for supplier in (
        Supplier.all_objects.select_related(
            "owner", "region", "nps_catalog", "import_source__import_job"
        )
        .only(
            "id",
            "tax_id",
            "display_name",
            "legal_name",
            "owner_id",
            "owner_manual",
            "owner_source_name",
            "last_network_sync",
            "is_deleted",
            "region_id",
            "region__id",
            "region__code",
            "owner__id",
            "owner__first_name",
            "owner__last_name",
            "owner__username",
            "owner__is_active",
            "nps_catalog__id",
            "nps_catalog__supplier_id",
            "nps_catalog__owner_name",
            "nps_catalog__district",
            "nps_catalog__source_name",
            "nps_catalog__imported_at",
            "nps_catalog__import_batch_id",
            "import_source__id",
            "import_source__supplier_id",
            "import_source__import_job_id",
            "import_source__observed_at",
            "import_source__sheet",
            "import_source__row_numbers",
            "import_source__display_name",
            "import_source__city",
            "import_source__state",
            "import_source__districts",
            "import_source__activity_branch",
            "import_source__technician_candidates",
            "import_source__technician_name",
            "import_source__import_job__id",
            "import_source__import_job__original_name",
            "import_source__import_job__segment",
            "import_source__import_job__state",
            "import_source__import_job__confirmed_at",
        )
        .order_by("pk")
    ):
        tax = complete_tax_id(supplier.tax_id)
        key = tax if tax and int(tax) else f"invalid-{supplier.pk}"
        groups[key].append(supplier)
    rows = [
        _group_row(
            key if not key.startswith("invalid-") else members[0].tax_id,
            members,
            references.get(key),
            batch_id,
        )
        for key, members in groups.items()
    ]
    return sorted(rows, key=lambda row: (name_key(row.name), row.tax_id))


def filtered_registry(rows, query="", status=""):
    query = clean_name(query)
    key = name_key(query)
    digits = re.sub(r"\D", "", query) if re.fullmatch(r"[0-9./\s-]+", query) else ""
    if key:
        rows = [
            r
            for r in rows
            if (digits and digits in r.tax_id)
            or any(
                key in name_key(value)
                for value in [
                    r.name,
                    r.technician,
                    *r.regions,
                    *(s["name"] for s in r.sources),
                ]
            )
        ]
    return [r for r in rows if r.state == status] if status in STATES else rows


def reference_row(tax_id, rows=None):
    row = next(
        (
            r
            for r in (registry_rows() if rows is None else rows)
            if r.tax_id == tax_id and r.reviewable
        ),
        None,
    )
    if row is None:
        raise Http404("CNPJ não encontrado no cadastro de fornecedores.")
    return row


@transaction.atomic
def review_reference(*, actor, tax_id, technician, reason, revision, directory_version):
    if not is_operafrota_admin(actor) or not is_verified(actor):
        raise PermissionDenied
    row = reference_row(tax_id)
    list(
        Supplier.all_objects.select_for_update()
        .filter(pk__in=row.member_ids)
        .order_by("pk")
    )
    row = reference_row(tax_id)
    if revision != row.revision:
        raise ValidationError(
            "As fontes ou a revisão mudaram. Atualize as fontes antes de salvar."
        )
    if directory_version != directory_revision():
        raise ValidationError(
            "O cadastro de técnicos mudou. Atualize as fontes antes de salvar."
        )
    # Re-read under lock: an edited NDE/name must not be silently confirmed from an old form.
    selected = (
        Technician.objects.select_for_update()
        .select_related("origin_region")
        .get(pk=technician.pk)
    )
    if selected.updated_at != technician.updated_at:
        raise ValidationError(
            "O técnico foi editado. Atualize as fontes antes de confirmar."
        )
    if not nde_regions().filter(pk=selected.origin_region_id).exists():
        raise ValidationError("Selecione um técnico com NDE de origem válido e ativo.")
    name, reason = selected.name, clean_name(reason)
    if not 5 <= len(reason) <= 500:
        raise ValidationError("Registre o motivo da revisão, com 5 a 500 caracteres.")
    before = {
        "tax_id": tax_id,
        "technician_name": row.reference.technician_name if row.reference else "",
        "technician_id": row.reference.technician_id if row.reference else None,
        "current_technician_name": row.technician,
        "nde": (
            row.reference.technician.origin_region.code
            if row.reference and row.reference.technician_id
            else ""
        ),
        "supplier_ids": list(row.member_ids),
        "sources": [
            {
                "name": s["name"],
                "original_spelling": s["spelling"],
                "origin": s["label"],
                "supplier_id": s["supplier_id"],
                "owner_id": s["owner_id"],
                "file": s["file"],
                "seen_at": s["seen_at"].isoformat() if s["seen_at"] else None,
                "considered": s["considered"],
                "manual": s["manual"],
                "active": s["active"],
            }
            for s in row.sources
        ],
    }
    reference, _ = SupplierTechnicianReference.objects.update_or_create(
        tax_id=tax_id,
        defaults={
            "technician_name": name,
            "technician": selected,
            "reason": reason,
            "reviewed_by": actor,
            "source_fingerprint": row.fingerprint,
            "automatically_linked": False,
        },
    )
    AuditEvent.log(
        actor,
        "supplier.reference.review",
        reference,
        before,
        {
            "tax_id": tax_id,
            "technician_name": name,
            "technician_id": selected.pk,
            "nde": selected.origin_region.code,
            "reason": reason,
            "original_records_preserved": True,
            "portfolios_unchanged": True,
        },
    )
    return reference

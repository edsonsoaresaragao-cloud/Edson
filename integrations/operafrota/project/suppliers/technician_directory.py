"""Technician names and NDE origins; this directory does not create login access."""

import hashlib
import json
import re

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q

from accounts.roles import is_operafrota_admin
from accounts.models import UserProfile
from audits.models import AuditEvent
from corporate_access.security import is_verified
from vehicles.filtering import search_text
from vehicles.models import Region, Supplier
from .models import Technician, TechnicianAlias, SupplierImportSource

MISSING_NAMES = {
    "",
    "-",
    "sem responsavel",
    "sem tecnico",
    "nao informado",
    "nao informada",
}


def clean_name(value):
    return " ".join(str(value or "").split())


def name_key(value):
    return search_text(clean_name(value)).casefold()


def nde_regions():
    return Region.objects.filter(code__iregex=r"^NDE[0-9]+$").order_by("code")


def _require_admin(actor):
    if not is_operafrota_admin(actor) or not is_verified(actor):
        raise PermissionDenied


def _reserve_alias(technician, region_id, key):
    alias, _ = TechnicianAlias.objects.get_or_create(
        origin_region_id=region_id, name_key=key, defaults={"technician": technician}
    )
    if alias.technician_id != technician.pk:
        raise ValidationError(
            "O cadastro de técnicos mudou. Atualize a página e tente novamente."
        )


@transaction.atomic
def sync_technicians():
    """Add known source names without overwriting edits or confirming a supplier."""
    regions = {r.code.upper(): r.pk for r in nde_regions()}
    known = set(TechnicianAlias.objects.values_list("origin_region_id", "name_key"))
    known.update(Technician.objects.values_list("origin_region_id", "name_key"))
    candidates = []
    for source in SupplierImportSource.objects.filter(
        import_job__state="done",
        import_job__confirmed_at__isnull=False,
        supplier__is_deleted=False,
    ).only("technician_candidates"):
        for candidate in source.technician_candidates:
            region_id = regions.get(clean_name(candidate["nde"]).upper())
            if region_id:
                candidates.append((region_id, candidate["name"]))
    profiles = (
        UserProfile.objects.filter(
            region_id__in=regions.values(),
            user__is_active=True,
            access_deleted_at__isnull=True,
        )
        .filter(
            Q(user__is_superuser=True)
            | Q(
                user__user_permissions__content_type__app_label="tracking",
                user__user_permissions__codename="view_episode",
            )
            | Q(
                user__groups__permissions__content_type__app_label="tracking",
                user__groups__permissions__codename="view_episode",
            )
        )
        .select_related("user")
        .only(
            "region_id",
            "user_id",
            "user__id",
            "user__first_name",
            "user__last_name",
            "user__username",
        )
        .distinct()
    )
    for profile in profiles:
        candidates.append(
            (profile.region_id, profile.user.get_full_name() or profile.user.username)
        )
    for supplier in Supplier.objects.select_related(
        "owner", "region", "nps_catalog"
    ).only(
        "id",
        "region_id",
        "owner_id",
        "owner_source_name",
        "region__id",
        "region__code",
        "owner__id",
        "owner__first_name",
        "owner__last_name",
        "owner__username",
        "owner__is_active",
        "nps_catalog__id",
        "nps_catalog__supplier_id",
        "nps_catalog__district",
        "nps_catalog__owner_name",
    ):
        values = []
        if supplier.region_id and supplier.region.code.upper() in regions:
            region_id = supplier.region_id
            if supplier.owner_id and supplier.owner.is_active:
                values.append(
                    (
                        region_id,
                        supplier.owner.get_full_name() or supplier.owner.username,
                        False,
                    )
                )
            values.append((region_id, supplier.owner_source_name, True))
        catalog = getattr(supplier, "nps_catalog", None)
        if catalog:
            # Only an explicit NDE in this source establishes its origin.
            region_id = regions.get(clean_name(catalog.district).upper())
            if region_id:
                values.append((region_id, catalog.owner_name, True))
        for region_id, raw, split in values:
            for part in re.split(r"[/;]", raw) if split else [raw]:
                name = clean_name(part)
                if 2 <= len(name) <= 150 and name_key(name) not in MISSING_NAMES:
                    candidates.append((region_id, name))
    created = 0
    for region_id, name in candidates:
        key = name_key(name)
        if (region_id, key) in known:
            continue
        technician, new = Technician.objects.get_or_create(
            origin_region_id=region_id, name_key=key, defaults={"name": name}
        )
        _reserve_alias(technician, region_id, key)
        known.add((region_id, key))
        created += int(new)
    return created


def technician_revision(technician):
    return technician.updated_at.isoformat()


def directory_revision():
    versions = list(
        Technician.objects.order_by("pk").values_list(
            "pk", "name", "origin_region_id", "updated_at"
        )
    )
    return hashlib.sha256(
        json.dumps(versions, default=str, ensure_ascii=False).encode()
    ).hexdigest()


@transaction.atomic
def save_technician(*, actor, name, origin_region, technician_id=None, revision=""):
    _require_admin(actor)
    name = clean_name(name)
    key = name_key(name)
    if not 2 <= len(name) <= 150 or key in MISSING_NAMES:
        raise ValidationError("Informe o nome de um técnico, com 2 a 150 caracteres.")
    if not nde_regions().filter(pk=origin_region.pk).exists():
        raise ValidationError("Selecione um NDE de origem válido e ativo.")
    technician = (
        Technician.objects.select_for_update().get(pk=technician_id)
        if technician_id
        else Technician()
    )
    if technician_id and revision != technician_revision(technician):
        raise ValidationError(
            "Este técnico foi editado. Atualize a página antes de salvar."
        )
    duplicate = Technician.objects.filter(
        origin_region=origin_region, name_key=key
    ).exclude(pk=technician.pk)
    alias = TechnicianAlias.objects.filter(
        origin_region=origin_region, name_key=key
    ).exclude(technician_id=technician.pk)
    if duplicate.exists() or alias.exists():
        raise ValidationError(
            "Este nome já está cadastrado neste NDE. Edite ou selecione o técnico existente."
        )
    before = (
        {
            "name": technician.name,
            "origin_region_id": technician.origin_region_id,
            "nde": technician.origin_region.code,
        }
        if technician.pk
        else {}
    )
    if technician.pk:
        _reserve_alias(technician, technician.origin_region_id, technician.name_key)
    technician.name, technician.name_key, technician.origin_region = (
        name,
        key,
        origin_region,
    )
    technician.save()
    _reserve_alias(technician, origin_region.pk, key)
    from .technician_links import reconcile_technician_links

    reconcile_technician_links(actor)
    AuditEvent.log(
        actor,
        "technician.update" if before else "technician.create",
        technician,
        before,
        {
            "name": name,
            "origin_region_id": origin_region.pk,
            "nde": origin_region.code,
            "inherited_by_suppliers": technician.supplier_references.count(),
            "portfolios_unchanged": True,
        },
    )
    return technician

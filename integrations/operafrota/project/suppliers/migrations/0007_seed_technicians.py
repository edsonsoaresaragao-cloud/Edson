import re
import unicodedata
from collections import defaultdict

from django.db import migrations
from django.db.models import Q


def seed_directory(apps, schema_editor):
    alias = schema_editor.connection.alias
    Supplier = apps.get_model("vehicles", "Supplier")
    Region = apps.get_model("vehicles", "Region")
    Catalog = apps.get_model("suppliers", "SupplierNPSCatalog")
    Technician = apps.get_model("suppliers", "Technician")
    SourceAlias = apps.get_model("suppliers", "TechnicianAlias")
    Reference = apps.get_model("suppliers", "SupplierTechnicianReference")
    Profile = apps.get_model("accounts", "UserProfile")
    regions = {
        code.upper(): pk
        for pk, code in Region.objects.using(alias)
        .filter(is_deleted=False)
        .values_list("pk", "code")
        if re.fullmatch(r"NDE[0-9]+", code, re.I)
    }
    valid_ids = set(regions.values())
    origins = defaultdict(set)
    technicians = {t.pk: t for t in Technician.objects.using(alias).all()}
    known = {(t.origin_region_id, t.name_key): t for t in technicians.values()}
    known.update(
        {
            (region_id, key): technicians[technician_id]
            for region_id, key, technician_id in SourceAlias.objects.using(
                alias
            ).values_list("origin_region_id", "name_key", "technician_id")
        }
    )

    def add(region_id, raw, split=True):
        if region_id not in valid_ids:
            return None
        technician = None
        for part in re.split(r"[/;]", str(raw or "")) if split else [str(raw or "")]:
            name = " ".join(part.split())
            key = "".join(
                c
                for c in unicodedata.normalize("NFKD", name)
                if not unicodedata.combining(c)
            ).casefold()
            if not 2 <= len(name) <= 150 or key in {
                "-",
                "sem responsavel",
                "sem tecnico",
                "nao informado",
                "nao informada",
            }:
                continue
            if (region_id, key) in known:
                technician = known[region_id, key]
                continue
            technician, _ = Technician.objects.using(alias).get_or_create(
                origin_region_id=region_id, name_key=key, defaults={"name": name}
            )
            SourceAlias.objects.using(alias).get_or_create(
                origin_region_id=region_id,
                name_key=key,
                defaults={"technician_id": technician.pk},
            )
            known[region_id, key] = technician
        return technician

    profiles = (
        Profile.objects.using(alias)
        .filter(
            region_id__in=valid_ids,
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
        .distinct()
    )
    for profile in profiles:
        user = profile.user
        add(
            profile.region_id,
            f"{user.first_name} {user.last_name}".strip() or user.username,
            False,
        )

    for supplier in (
        Supplier.objects.using(alias)
        .select_related("owner")
        .filter(is_deleted=False)
        .order_by("pk")
    ):
        tax = re.sub(r"[./\s-]", "", supplier.tax_id)
        if supplier.region_id in valid_ids and re.fullmatch(r"[0-9]{14}", tax):
            origins[tax].add(supplier.region_id)
        if supplier.owner_id and supplier.owner.is_active:
            owner = supplier.owner
            add(
                supplier.region_id,
                f"{owner.first_name} {owner.last_name}".strip() or owner.username,
                False,
            )
        add(supplier.region_id, supplier.owner_source_name)
    for catalog in (
        Catalog.objects.using(alias).filter(supplier__is_deleted=False).order_by("pk")
    ):
        add(regions.get(catalog.district.strip().upper()), catalog.owner_name)
    # An old reviewed name inherits only when its originating NDE is unambiguous.
    for reference in Reference.objects.using(alias).all():
        if reference.technician_id is None and len(origins[reference.tax_id]) == 1:
            technician = add(
                next(iter(origins[reference.tax_id])), reference.technician_name, False
            )
            if technician:
                Reference.objects.using(alias).filter(pk=reference.pk).update(
                    technician_id=technician.pk
                )


class Migration(migrations.Migration):
    dependencies = [
        ("suppliers", "0006_technician_directory"),
        ("accounts", "0002_deleted_access"),
    ]
    operations = [migrations.RunPython(seed_directory, migrations.RunPython.noop)]

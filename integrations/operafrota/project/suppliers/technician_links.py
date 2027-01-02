"""Associate source names with registered technicians, keeping manual decisions first."""

from collections import defaultdict

from django.db import transaction

from audits.models import AuditEvent
from .models import SupplierTechnicianReference, Technician, TechnicianAlias
from .technician_directory import MISSING_NAMES, name_key


class TechnicianIndex:
    def __init__(self):
        self.people = {
            t.pk: t for t in Technician.objects.select_related("origin_region")
        }
        self.pairs, self.names = defaultdict(set), defaultdict(set)
        for person in self.people.values():
            self.add(person.origin_region.code, person.name_key, person.pk)
        for nde, key, pk in TechnicianAlias.objects.values_list(
            "origin_region__code", "name_key", "technician_id"
        ):
            self.add(nde, key, pk)

    def add(self, nde, key, pk):
        self.pairs[nde.upper(), key].add(pk)
        self.names[key].add(pk)

    def find(self, name, nde="", manual=False):
        key = name_key(name)
        if key in MISSING_NAMES or (not manual and key == name_key("Giancarlo Nunes")):
            return None
        ids = self.pairs.get((nde.upper(), key)) or self.names.get(key, set())
        return self.people[next(iter(ids))] if len(ids) == 1 else None

    def resolve_sources(self, row):
        sources = [s for s in row.sources if s["considered"] and s["active"]]
        # A valid daily report explicitly names the technician. Login ownership is a fallback.
        daily = [s for s in sources if s["kind"] == "daily"]
        named = [s for s in sources if s["kind"] in {"network", "nps"}]
        selected = daily or named or [s for s in sources if s["kind"] == "owner"]
        people = [self.find(s["name"], s.get("nde", "")) for s in selected]
        ids = {p.pk for p in people if p}
        return (
            self.people[next(iter(ids))]
            if people and all(people) and len(ids) == 1
            else None
        )

    def resolve_legacy(self, row):
        candidates = [
            self.find(row.reference.technician_name, nde, manual=True)
            for nde in row.regions or [""]
        ]
        ids = {p.pk for p in candidates if p}
        return self.people[next(iter(ids))] if len(ids) == 1 else None


@transaction.atomic
def reconcile_technician_links(actor=None):
    """Safe source reconciliation; never reassign login portfolios or manual FK references."""
    from .registry import registry_rows

    index = TechnicianIndex()
    stats = {"linked": 0, "repaired": 0, "unlinked": 0, "pending": 0}
    for row in registry_rows():
        if not row.reviewable:
            continue
        previous = row.reference
        if previous and not previous.automatically_linked:
            if previous.technician_id:
                continue
            person = index.resolve_legacy(row)
            if not person:
                stats["pending"] += 1
                continue
            locked = SupplierTechnicianReference.objects.select_for_update().get(
                pk=previous.pk
            )
            if (
                locked.automatically_linked
                or locked.technician_id
                or locked.reviewed_at != previous.reviewed_at
            ):
                continue
            locked.technician = person
            locked.save(update_fields=["technician"])
            AuditEvent.log(
                actor,
                "technician.link.repair",
                locked,
                {"technician_id": None},
                {
                    "technician_id": person.pk,
                    "technician_name": person.name,
                    "nde": person.origin_region.code,
                    "portfolios_unchanged": True,
                },
            )
            stats["repaired"] += 1
            continue
        person = index.resolve_sources(row)
        if person is None:
            stats["pending"] += 1
        if previous is None and person is None:
            continue
        pk = person.pk if person else None
        if (
            previous
            and previous.technician_id == pk
            and previous.source_fingerprint == row.fingerprint
        ):
            continue
        reason = (
            "Vínculo automático por nome cadastrado e NDE de origem."
            if person
            else "Vínculo automático suspenso: confira os nomes e NDEs nas fontes."
        )
        (
            reference,
            created,
        ) = SupplierTechnicianReference.objects.select_for_update().get_or_create(
            tax_id=row.tax_id,
            defaults={
                "automatically_linked": True,
                "reviewed_by": actor,
                "technician": person,
                "technician_name": person.name if person else "",
                "source_fingerprint": row.fingerprint,
                "reason": reason,
            },
        )
        if not reference.automatically_linked:
            continue
        before = (
            {}
            if created
            else {
                "technician_id": reference.technician_id,
                "technician_name": reference.technician_name,
            }
        )
        if not created:
            reference.technician = person
            reference.technician_name = person.name if person else ""
            reference.source_fingerprint = row.fingerprint
            reference.reason = reason
            reference.reviewed_by = actor
            reference.save(
                update_fields=[
                    "technician",
                    "technician_name",
                    "source_fingerprint",
                    "reason",
                    "reviewed_by",
                    "reviewed_at",
                ]
            )
        AuditEvent.log(
            actor,
            "technician.link.auto",
            reference,
            before,
            {
                "tax_id": row.tax_id,
                "technician_id": pk,
                "technician_name": person.name if person else "",
                "reason": reason,
                "nde": person.origin_region.code if person else "",
                "sources": [
                    {"name": s["name"], "nde": s.get("nde", ""), "origin": s["label"]}
                    for s in row.sources
                    if s["considered"]
                ],
                "portfolios_unchanged": True,
            },
        )
        stats["linked" if person else "unlinked"] += 1
    return stats

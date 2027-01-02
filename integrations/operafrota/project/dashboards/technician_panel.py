"""Weekly production by technician: one source for cards, table and detail.

Production is a unique SS + plate pair whose delivery was confirmed in the system.
A confirmation stops counting when the same pair shows up in a base of a later day
or when its follow-up is reopened, so the most recent situation always prevails.
"""

import re
from collections import defaultdict
from datetime import timedelta

from django.contrib.contenttypes.models import ContentType
from django.db.models import Max
from django.utils import timezone

from accounts.access import visible_episodes, visible_suppliers
from audits.models import AuditEvent
from suppliers.models import (
    SupplierTechnicianReference,
    Technician,
    TechnicianWeeklyGoal,
)
from suppliers.technician_directory import name_key
from suppliers.technician_goals import week_start
from tracking.models import DailySnapshotItem, DeliveryConfirmation, Episode
from vehicles.filtering import complete_tax_id, format_tax_id
from vehicles.models import Supplier

UNLINKED_LABEL = "Sem técnico vinculado"
SORT_KEYS = {
    "tecnico": "name_key",
    "nde": "nde",
    "negociado": "goal",
    "realizado": "realized",
    "atingimento": "percent",
    "fornecedores": "active_suppliers",
    "producao": "per_supplier",
    "sem-producao": "idle_suppliers",
    "parados": "parked",
    "dias": "idle_days",
}
TEXT_SORTS = {"tecnico", "nde"}


def last_closed_week():
    return week_start() - timedelta(days=7)


def pair_key(plate, service_order):
    return tuple(
        re.sub(r"[\s-]+", "", str(value)).upper() for value in (plate, service_order)
    )


def _valid_tax(value):
    tax = complete_tax_id(value or "")
    return tax if tax and int(tax) else ""


def _ratio(total, quantity):
    return total / quantity if quantity else None


def week_conclusions(monday):
    """Each pair once, in the week of its first confirmation still in force."""
    records = DeliveryConfirmation.objects.filter(
        confirmed_update__isnull=False,
        episode__is_deleted=False,
        episode__vehicle__is_deleted=False,
    )
    sunday = monday + timedelta(days=6)
    plates = records.filter(confirmed_date__range=(monday, sunday)).values("plate")
    candidates = list(
        records.filter(plate__in=plates)
        .select_related("episode__supplier")
        .order_by("confirmed_at", "pk")
    )
    if not candidates:
        return []
    last_open = {}
    for plate, order, day in (
        DailySnapshotItem.objects.filter(plate__in=plates)
        .order_by()
        .values_list("plate", "service_order")
        .annotate(day=Max("snapshot__snapshot_date"))
    ):
        key = pair_key(plate, order)
        last_open[key] = max(day, last_open.get(key, day))
    reopened = dict(
        AuditEvent.objects.filter(
            action="reopen",
            content_type=ContentType.objects.get_for_model(Episode),
            object_id__in=Episode.objects.filter(vehicle__plate__in=plates).values(
                "pk"
            ),
        )
        .order_by()
        .values_list("object_id")
        .annotate(moment=Max("created_at"))
    )
    first = {}
    for record in candidates:
        key = pair_key(record.plate, record.service_order)
        moment = reopened.get(record.episode_id)
        if (
            key in first
            or record.prorrogated_at
            or last_open.get(key, record.confirmed_date) > record.confirmed_date
            or (moment and moment > record.confirmed_at)
        ):
            continue
        first[key] = record
    return [
        record
        for record in first.values()
        if monday <= record.confirmed_date <= sunday
    ]


class _Group:
    def __init__(self, technician=None):
        self.technician = technician
        self.portfolio = set()
        self.conclusions = []
        self.suppliers = set()
        self.parked = {}

    def park(self, plates):
        for plate, days in plates.items():
            self.parked[plate] = max(days, self.parked.get(plate, 0))

    def row(self, goal=None):
        technician, realized = self.technician, len(self.conclusions)
        percent = realized * 100 / goal if goal else None
        return {
            "technician": technician,
            "name": technician.name if technician else UNLINKED_LABEL,
            "name_key": name_key(technician.name) if technician else "",
            "nde": technician.origin_region.code if technician else "",
            "goal": goal,
            "realized": realized,
            # A rounded label must not announce a goal that was not reached.
            "percent": (
                min(percent, 99.9) if goal and realized < goal else percent
            ),
            "reached": bool(goal) and realized >= goal,
            "portfolio": len(self.portfolio),
            "active_suppliers": len(self.suppliers),
            "per_supplier": _ratio(realized, len(self.suppliers)),
            "idle_suppliers": len(self.portfolio - self.suppliers),
            "parked": len(self.parked),
            "idle_days": _ratio(sum(self.parked.values()), len(self.parked)),
            "conclusions": self.conclusions,
            "group": self,
        }


def _summary(rows):
    """Averages by technician with a portfolio; idle days by parked plate."""
    rows = [row for row in rows if row["portfolio"]]
    parked = _Group()
    for row in rows:
        parked.park(row["group"].parked)
    realized = sum(row["realized"] for row in rows)
    active = sum(row["active_suppliers"] for row in rows)
    return {
        "technicians": len(rows),
        "active_suppliers": _ratio(active, len(rows)),
        "realized": _ratio(realized, len(rows)),
        "per_supplier": _ratio(realized, active),
        "parked": _ratio(sum(row["parked"] for row in rows), len(rows)),
        "idle_days": _ratio(sum(parked.parked.values()), len(parked.parked)),
    }


def _trend(value, average, lower_is_better=False):
    if value is None or average is None:
        return None
    value, average = round(value, 1), round(average, 1)
    if value == average:
        return None
    above = value > average
    return {
        "symbol": "▲" if above else "▼",
        "text": "acima da média geral" if above else "abaixo da média geral",
        "better": above != lower_is_better,
    }


def _trends(values, averages):
    return {
        key: _trend(values[key], averages[key], key in {"parked", "idle_days"})
        for key in (
            "active_suppliers",
            "realized",
            "per_supplier",
            "parked",
            "idle_days",
        )
    }


def _totals(rows):
    total = _Group()
    for row in rows:
        group = row["group"]
        total.portfolio |= group.portfolio
        total.suppliers |= group.suppliers
        total.conclusions += group.conclusions
        total.park(group.parked)
    with_goal = [row for row in rows if row["goal"]]
    result = total.row()
    result["goal"] = sum(row["goal"] for row in with_goal)
    realized = sum(row["realized"] for row in with_goal)
    result["reached"] = bool(result["goal"]) and realized >= result["goal"]
    result["percent"] = (
        realized * 100 / result["goal"] if result["goal"] else None
    )
    if result["goal"] and not result["reached"]:
        result["percent"] = min(result["percent"], 99.9)
    return result


class TechnicianPanel:
    """Authorized rows for one week, plus the averages of every NDE."""

    def __init__(self, user, monday):
        self.monday, self.sunday = monday, monday + timedelta(days=6)
        self.in_progress = self.sunday >= timezone.localdate()
        self.restricted = not user.has_perm("tracking.view_all_episodes")
        self.technicians = list(Technician.objects.select_related("origin_region"))
        self.goals = {}
        for technician, plates in (
            TechnicianWeeklyGoal.objects.filter(valid_from__lte=monday)
            .order_by("valid_from")
            .values_list("technician_id", "plates")
        ):
            self.goals[technician] = plates
        self.links = {
            _valid_tax(tax): technician
            for tax, technician in SupplierTechnicianReference.objects.filter(
                technician__isnull=False
            ).values_list("tax_id", "technician_id")
        }
        conclusions = week_conclusions(monday)
        suppliers = list(Supplier.objects.values_list("pk", "tax_id"))
        parked = list(
            Episode.objects.filter(
                closed_at__isnull=True, bi_present=True, vehicle__is_deleted=False
            ).values_list("pk", "vehicle_id", "supplier__tax_id", "bi_idle_days")
        )
        everything = self._rows(conclusions, suppliers, parked)
        self.averages = _summary(everything[0])
        if self.restricted:
            episodes = set(visible_episodes(user).values_list("pk", flat=True))
            allowed = set(visible_suppliers(user).values_list("pk", flat=True))
            rows, self.unlinked = self._rows(
                [item for item in conclusions if item.episode_id in episodes],
                [item for item in suppliers if item[0] in allowed],
                [item for item in parked if item[0] in episodes],
            )
            self.rows = [
                row
                for row in rows
                if row["portfolio"] or row["realized"] or row["parked"]
            ]
        else:
            self.rows, self.unlinked = everything
        for row in self.rows:
            row["trends"] = _trends(row, self.averages)

    def _rows(self, conclusions, suppliers, parked):
        groups = {item.pk: _Group(item) for item in self.technicians}
        unlinked = _Group()

        def group_for(tax):
            return groups.get(self.links.get(tax), unlinked)

        for _, raw in suppliers:
            tax = _valid_tax(raw)
            if tax in self.links:
                group_for(tax).portfolio.add(tax)
        for record in conclusions:
            supplier = record.episode.supplier
            tax = _valid_tax(supplier.tax_id) if supplier else ""
            group = group_for(tax)
            group.conclusions.append(
                {
                    "episode_id": record.episode_id,
                    "plate": record.plate,
                    "service_order": record.service_order,
                    "supplier": supplier.display_name if supplier else "",
                    "tax_id": format_tax_id(tax),
                    "concluded_at": record.confirmed_at,
                    "origin": "CNPJ" if group is not unlinked else "Sem vínculo",
                }
            )
            if supplier:
                group.suppliers.add(tax or supplier.pk)
        for _, vehicle, raw, days in parked:
            group_for(_valid_tax(raw)).park({vehicle: days or 0})
        return (
            [group.row(self.goals.get(pk)) for pk, group in groups.items()],
            unlinked.row(),
        )

    def select(self, nde="", query="", sort="tecnico", descending=False):
        key = name_key(query)
        rows = [
            row
            for row in self.rows
            if (not nde or row["nde"] == nde) and key in row["name_key"]
        ]
        rows.sort(key=lambda row: (row["name_key"], row["nde"]))
        field = SORT_KEYS[sort]
        known = [row for row in rows if row[field] is not None]
        known.sort(key=lambda row: row[field], reverse=descending)
        rows = known + [row for row in rows if row[field] is None]
        summary = _summary(rows)
        shown = rows if nde or key else [*rows, self.unlinked]
        return {
            "rows": rows,
            "summary": summary,
            "trends": _trends(summary, self.averages),
            "totals": _totals(shown),
            "show_unlinked_row": not (nde or key),
        }

    def technician_row(self, pk):
        return next((row for row in self.rows if row["technician"].pk == pk), None)

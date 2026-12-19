"""Current-year NPS consolidation within the selected supplier portfolio."""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from django import forms

from suppliers.models import NPSSnapshot, SupplierVisit
from vehicles.filtering import format_tax_id

MONTHS = (
    "Janeiro",
    "Fevereiro",
    "Março",
    "Abril",
    "Maio",
    "Junho",
    "Julho",
    "Agosto",
    "Setembro",
    "Outubro",
    "Novembro",
    "Dezembro",
)


class NPSPeriodForm(forms.Form):
    nps_ano = forms.ChoiceField(
        label="Ano",
        choices=(),
        error_messages={"invalid_choice": "Selecione o ano vigente."},
    )
    nps_mes = forms.ChoiceField(
        label="Mês",
        required=False,
        choices=[("", "Todos os meses")]
        + [(str(i), month) for i, month in enumerate(MONTHS, 1)],
        error_messages={"invalid_choice": "Selecione um mês válido."},
    )

    def __init__(self, params, today):
        month = params.get("nps_mes", "").strip()
        if month.isascii() and month.isdecimal() and len(month) <= 2:
            month = str(int(month))
        super().__init__(
            data={
                "nps_ano": params.get("nps_ano", "").strip() or str(today.year),
                "nps_mes": month,
            },
            auto_id="dashboard-%s",
            label_suffix="",
        )
        self.fields["nps_ano"].choices = [(str(today.year), str(today.year))]
        for field in self.fields.values():
            field.widget.attrs.update(
                {"class": "form-select", "form": "dashboard-filters"}
            )


def consolidated_nps(supplier_ids, start, end):
    groups = {}
    snapshots = (
        NPSSnapshot.objects.filter(
            supplier_id__in=supplier_ids,
            reference_period__gte=start,
            reference_period__lt=end,
        )
        .values(
            "supplier__tax_id",
            "supplier__display_name",
            "responses",
            "promoters",
            "neutrals",
            "detractors",
            "nps",
        )
        .order_by("supplier__tax_id")
    )
    for snapshot in snapshots.iterator():
        tax = snapshot["supplier__tax_id"]
        row = groups.setdefault(
            tax,
            {
                "supplier__tax_id": tax,
                "cnpj": format_tax_id(tax),
                "supplier__display_name": snapshot["supplier__display_name"],
                "responses": 0,
                "weighted_score": Decimal(0),
                "unscored": False,
            },
        )
        count = snapshot["responses"]
        row["responses"] += count
        if not count:
            continue
        classified = (
            snapshot["promoters"] + snapshot["neutrals"] + snapshot["detractors"]
        )
        if classified == count:
            # Exact calculation from response categories whenever available.
            row["weighted_score"] += (
                Decimal(snapshot["promoters"] - snapshot["detractors"]) * 100
            )
        elif snapshot["nps"] is not None and -100 <= snapshot["nps"] <= 100:
            # Older summaries may only have NPS and volume, without categories.
            row["weighted_score"] += snapshot["nps"] * count
        else:
            row["unscored"] = True
    for row in groups.values():
        score = row.pop("weighted_score")
        unavailable = row.pop("unscored")
        row["nps"] = (
            (score / row["responses"]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if row["responses"] and not unavailable
            else None
        )
    return sorted(
        groups.values(),
        key=lambda row: (
            -row["responses"],
            row["supplier__display_name"].casefold(),
            row["supplier__tax_id"],
        ),
    )


def nps_context(episodes, params, today):
    form = NPSPeriodForm(params, today)
    context = {
        "nps_period_form": form,
        "nps_current_year": today.year,
        "nps_rows": [],
        "nps_visited": 0,
        "nps_pending_visits": 0,
        "nps_coverage": 0,
        "nps_period_label": "Período inválido",
    }
    if not form.is_valid():
        return context
    year = int(form.cleaned_data["nps_ano"])
    month = int(form.cleaned_data["nps_mes"]) if form.cleaned_data["nps_mes"] else None
    start = date(year, month or 1, 1)
    end = date(year + 1, 1, 1) if month in (None, 12) else date(year, month + 1, 1)
    label = f"{MONTHS[month - 1]} de {year}" if month else f"Ano {year}"
    suppliers = set()
    districts = {}
    for supplier_id, tax, district in (
        episodes.exclude(supplier=None)
        .order_by()
        .values_list("supplier_id", "supplier__tax_id", "region__code")
        .distinct()
    ):
        suppliers.add(supplier_id)
        districts.setdefault(tax, set()).add(district)
    rows = consolidated_nps(suppliers, start, end)
    for row in rows:
        row["supplier__region__code"] = ", ".join(
            sorted(districts.get(row["supplier__tax_id"], ()))
        )
    visited = (
        SupplierVisit.objects.filter(
            supplier_id__in=suppliers,
            visited_at__gte=start,
            visited_at__lt=end,
            visited_at__lte=today,
        )
        .order_by()
        .values("supplier_id")
        .distinct()
        .count()
    )
    return {
        **context,
        "nps_rows": rows,
        "nps_visited": visited,
        "nps_pending_visits": len(suppliers) - visited,
        "nps_coverage": round(100 * visited / len(suppliers), 1) if suppliers else 0,
        "nps_period_label": label,
    }

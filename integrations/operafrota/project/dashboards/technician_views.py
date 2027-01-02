import logging
from datetime import timedelta
from urllib.parse import urlencode

from django import forms
from django.contrib.auth.decorators import login_required, permission_required
from django.db import DatabaseError
from django.http import Http404
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_safe

from suppliers.technician_directory import nde_regions
from suppliers.technician_goals import week_start
from .technician_panel import (
    SORT_KEYS,
    TEXT_SORTS,
    TechnicianPanel,
    last_closed_week,
)

logger = logging.getLogger(__name__)
COLUMNS = (
    ("tecnico", "Técnico"),
    ("nde", "NDE"),
    ("negociado", "Negociado"),
    ("realizado", "Realizado na semana"),
    ("atingimento", "% atingimento"),
    ("fornecedores", "Fornec. ativos"),
    ("producao", "Prod. / fornec. ativo"),
    ("sem-producao", "Fornec. sem produção"),
    ("parados", "Parados (atual)"),
    ("dias", "Média dias parado (atual)"),
)


class PanelFilterForm(forms.Form):
    semana = forms.DateField(
        label="Semana",
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        error_messages={"invalid": "Informe uma data válida para a semana."},
    )
    nde = forms.ChoiceField(label="NDE", required=False)
    q = forms.CharField(
        label="Técnico",
        required=False,
        max_length=150,
        widget=forms.TextInput(attrs={"placeholder": "Pesquisar técnico"}),
    )

    def __init__(self, params):
        super().__init__(
            {
                "semana": params.get("semana") or last_closed_week().isoformat(),
                "nde": params.get("nde", ""),
                "q": params.get("q", ""),
            }
        )
        self.fields["nde"].choices = [("", "Todos os NDEs")] + [
            (region.code, region.code) for region in nde_regions()
        ]
        self.fields["semana"].widget.attrs["max"] = (
            week_start() + timedelta(days=6)
        ).isoformat()
        for name, field in self.fields.items():
            field.widget.attrs["class"] = (
                "form-select" if name == "nde" else "form-control"
            )

    def clean_semana(self):
        value = self.cleaned_data["semana"]
        if value.year < 2000:
            raise forms.ValidationError("Informe uma data válida para a semana.")
        monday = week_start(value)
        if monday > week_start():
            raise forms.ValidationError(
                "Escolha a semana atual ou uma semana anterior."
            )
        return monday


def _ordering(params):
    sort = params.get("ordem")
    if sort not in SORT_KEYS:
        sort = "tecnico"
    direction = params.get("dir")
    if direction not in {"asc", "desc"}:
        direction = "asc" if sort in TEXT_SORTS else "desc"
    return sort, direction


def _load(request, build):
    """Filters, period and a visible error state shared by panel and detail."""
    form = PanelFilterForm(request.GET)
    sort, direction = _ordering(request.GET)
    context = {"form": form, "sort": sort, "direction": direction}
    status = 200
    if form.is_valid():
        monday = form.cleaned_data["semana"]
        form.data["semana"] = monday.isoformat()
        filters = {
            "semana": monday.isoformat(),
            "nde": form.cleaned_data["nde"],
            "q": form.cleaned_data["q"],
        }
        context["query"] = urlencode({**filters, "ordem": sort, "dir": direction})
        try:
            panel = TechnicianPanel(request.user, monday)
            context.update(panel=panel, **build(panel, filters, sort, direction))
        except DatabaseError:
            logger.exception("Falha ao calcular o Painel Técnicos")
            context["load_error"] = True
            status = 503
    return context, status


@login_required
@permission_required("tracking.view_episode", raise_exception=True)
@require_safe
def technician_panel(request):
    def build(panel, filters, sort, direction):
        headers = []
        for key, label in COLUMNS:
            active = key == sort
            following = (
                ("desc" if direction == "asc" else "asc")
                if active
                else ("asc" if key in TEXT_SORTS else "desc")
            )
            headers.append(
                {
                    "label": label,
                    "state": (
                        ("ascending" if direction == "asc" else "descending")
                        if active
                        else ""
                    ),
                    "query": urlencode({**filters, "ordem": key, "dir": following}),
                }
            )
        return {
            "headers": headers,
            **panel.select(filters["nde"], filters["q"], sort, direction == "desc"),
        }

    context, status = _load(request, build)
    return render(request, "dashboards/technician_panel.html", context, status=status)


@login_required
@permission_required("tracking.view_episode", raise_exception=True)
@require_safe
def technician_panel_detail(request, pk=None):
    def build(panel, filters, sort, direction):
        row = panel.technician_row(pk) if pk else panel.unlinked
        if row is None:
            raise Http404("Técnico não encontrado.")
        return {"row": row}

    context, status = _load(request, build)
    back = reverse("technician_panel")
    context["back_url"] = f"{back}?{context['query']}" if "query" in context else back
    return render(
        request, "dashboards/technician_panel_detail.html", context, status=status
    )

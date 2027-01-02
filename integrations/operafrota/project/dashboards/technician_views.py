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
from accounts.access import visible_suppliers
from suppliers.models import Technician
from vehicles.filtering import complete_tax_id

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
    tecnico = forms.ChoiceField(label="Técnico", required=False)
    q = forms.CharField(
        label="Busca por nome",
        required=False,
        max_length=150,
        widget=forms.TextInput(attrs={"placeholder": "Pesquisar técnico"}),
    )

    def __init__(self, params, user):
        super().__init__(
            {
                "semana": params.get("semana") or last_closed_week().isoformat(),
                "nde": params.get("nde", "").strip().upper(),
                "tecnico": params.get("tecnico", ""),
                "q": params.get("q", ""),
            }
        )
        people = Technician.objects.select_related("origin_region")
        if not user.has_perm("tracking.view_all_episodes"):
            taxes = [
                tax
                for raw in visible_suppliers(user).values_list("tax_id", flat=True)
                if (tax := complete_tax_id(raw))
            ]
            people = people.filter(supplier_references__tax_id__in=taxes).distinct()
        self.people = {str(person.pk): person for person in people}
        self.technician_options = [
            {
                "value": str(person.pk),
                "text": f"{person.name} · {person.origin_region.code}",
                "nde": person.origin_region.code,
            }
            for person in self.people.values()
        ]
        regions = nde_regions()
        if not user.has_perm("tracking.view_all_episodes"):
            regions = regions.filter(
                pk__in={p.origin_region_id for p in self.people.values()}
            )
        self.fields["nde"].choices = [("", "Todos os NDEs")] + [
            (r.code, r.code) for r in regions
        ]
        self.fields["tecnico"].choices = [("", "Todos os técnicos")] + [
            (p["value"], p["text"]) for p in self.technician_options
        ]
        self.fields["tecnico"].widget.attrs["data-panel-technician"] = ""
        self.fields["semana"].widget.attrs["max"] = (
            week_start() + timedelta(days=6)
        ).isoformat()
        for name, field in self.fields.items():
            field.widget.attrs["class"] = (
                "form-select" if name in {"nde", "tecnico"} else "form-control"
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

    def clean(self):
        values = super().clean()
        person = self.people.get(values.get("tecnico"))
        if person and values.get("nde") and person.origin_region.code != values["nde"]:
            self.add_error("tecnico", "Selecione um técnico do NDE escolhido.")
        return values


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
    form = PanelFilterForm(request.GET, request.user)
    sort, direction = _ordering(request.GET)
    context = {
        "form": form,
        "sort": sort,
        "direction": direction,
        "technician_options": form.technician_options,
        "goal_directory_url": reverse("operations:technicians"),
    }
    status = 200
    if form.is_valid():
        monday = form.cleaned_data["semana"]
        form.data["semana"] = monday.isoformat()
        filters = {
            "semana": monday.isoformat(),
            "nde": form.cleaned_data["nde"],
            "q": form.cleaned_data["q"],
            "tecnico": form.cleaned_data["tecnico"],
        }
        context["query"] = urlencode({**filters, "ordem": sort, "dir": direction})
        goal_query = urlencode(
            {"semana": monday.isoformat(), "painel": context["query"]}
        )
        context["goal_directory_url"] = (
            f"{reverse('operations:technicians')}?{goal_query}"
        )
        try:
            panel = TechnicianPanel(request.user, monday)
            context.update(panel=panel, **build(panel, filters, sort, direction))
            for row in [*context.get("rows", []), context.get("row")]:
                if row and row["technician"]:
                    edit = reverse(
                        "operations:technician_edit", args=[row["technician"].pk]
                    )
                    row["goal_url"] = f"{edit}?{goal_query}"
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
            **panel.select(
                filters["nde"],
                filters["q"],
                sort,
                direction == "desc",
                filters["tecnico"],
            ),
        }

    context, status = _load(request, build)
    return render(request, "dashboards/technician_panel.html", context, status=status)


@login_required
@permission_required("tracking.view_episode", raise_exception=True)
@require_safe
def technician_panel_detail(request, pk=None):
    def build(panel, filters, sort, direction):
        selection = panel.select(
            filters["nde"], filters["q"], sort, direction == "desc", filters["tecnico"]
        )
        row = (
            next((row for row in selection["rows"] if row["technician"].pk == pk), None)
            if pk
            else selection["unlinked"]
        )
        if row is None:
            raise Http404("Técnico não encontrado.")
        return {"row": row}

    context, status = _load(request, build)
    back = reverse("technician_panel")
    context["back_url"] = f"{back}?{context['query']}" if "query" in context else back
    return render(
        request, "dashboards/technician_panel_detail.html", context, status=status
    )

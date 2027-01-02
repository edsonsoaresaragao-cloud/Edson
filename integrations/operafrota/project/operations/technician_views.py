from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.http import HttpResponseBadRequest, QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods
from django.utils.dateparse import parse_date

from accounts.roles import is_operafrota_admin
from audits.models import AuditEvent
from suppliers.models import Technician
from suppliers.registry import reference_row
from suppliers.technician_directory import (
    name_key,
    nde_regions,
    save_technician,
    sync_technicians,
    technician_revision,
)
from suppliers.technician_goals import (
    goal_changes,
    set_weekly_goal,
    week_start,
    with_weekly_goal,
)
from suppliers.technician_links import reconcile_technician_links
from .forms import TechnicianForm


def _return_cnpj(request):
    tax = request.GET.get("cnpj", "")
    return reference_row(tax).tax_id if tax else ""


def _directory_url(query):
    url = reverse("operations:technicians")
    return f"{url}?{query}" if query else url


def _goal_navigation(request, tax):
    raw = request.GET.get("semana", "").strip()
    try:
        day = parse_date(raw) if raw else week_start()
        if day is None or week_start(day).year < 2000:
            raise ValueError
    except ValueError as exc:
        raise ValidationError("Informe uma semana válida para editar a meta.") from exc
    monday = week_start(day)
    values = {"cnpj": tax} if tax else {}
    if raw:
        values["semana"] = monday.isoformat()
    panel_url = ""
    if request.GET.get("painel"):
        original = QueryDict(request.GET["painel"])
        query = urlencode(
            {
                key: original.get(key, "")
                for key in ("semana", "nde", "tecnico", "q", "ordem", "dir")
            }
        )
        values["painel"] = query
        panel_url = f"{reverse('technician_panel')}?{query}"
    return {
        "goal_week": monday,
        "return_query": urlencode(values),
        "panel_url": panel_url,
    }


@user_passes_test(is_operafrota_admin)
@require_http_methods(["GET", "POST"])
def technician_list(request):
    tax = _return_cnpj(request)
    try:
        navigation = _goal_navigation(request, tax)
    except ValidationError:
        return HttpResponseBadRequest("Informe uma semana válida para editar a meta.")
    if request.method == "POST":
        if request.POST.get("action") != "sync":
            return HttpResponseBadRequest("Ação inválida.")
        try:
            with transaction.atomic():
                count = sync_technicians()
                links = reconcile_technician_links(request.user)
                # A single directory event records this explicit administrative sync.
                if count:
                    target = Technician.objects.order_by("-pk").first()
                    AuditEvent.log(
                        request.user,
                        "technician.sync",
                        target,
                        after={"created": count, "portfolios_unchanged": True},
                    )
        except (IntegrityError, ValidationError):
            messages.error(
                request,
                "Não foi possível atualizar os nomes. Atualize a página e tente novamente.",
            )
            return redirect(_directory_url(navigation["return_query"]))
        messages.success(
            request,
            f"Nomes e vínculos conferidos. Técnicos acrescentados: {count}; "
            f"CNPJs vinculados: {links['linked']}; referências antigas associadas: {links['repaired']}.",
        )
        return redirect(_directory_url(navigation["return_query"]))
    q, nde = request.GET.get("q", "").strip(), request.GET.get("nde", "")
    technicians = with_weekly_goal(
        Technician.objects.select_related("origin_region").annotate(
            supplier_count=Count("supplier_references")
        ),
        navigation["goal_week"],
    )
    if nde:
        technicians = technicians.filter(origin_region__code=nde)
    if q:
        key = name_key(q)
        ids = [
            t.pk
            for t in technicians
            if key in name_key(t.name) or key in name_key(t.origin_region.code)
        ]
        technicians = technicians.filter(pk__in=ids)
    page = Paginator(
        technicians.order_by("origin_region__code", "name", "pk"), 50
    ).get_page(request.GET.get("page"))
    return render(
        request,
        "operations/technicians.html",
        {
            "page": page,
            "q": q,
            "nde": nde,
            "regions": nde_regions(),
            "return_cnpj": tax,
            "list_query": urlencode(
                {**QueryDict(navigation["return_query"]).dict(), "q": q, "nde": nde}
            ),
            **navigation,
        },
    )


@user_passes_test(is_operafrota_admin)
@require_http_methods(["GET", "POST"])
def technician_edit(request, pk=None):
    tax = _return_cnpj(request)
    try:
        navigation = _goal_navigation(request, tax)
    except ValidationError:
        return HttpResponseBadRequest("Informe uma semana válida para editar a meta.")
    technician = (
        get_object_or_404(Technician.objects.select_related("origin_region"), pk=pk)
        if pk
        else None
    )
    goal_record = (
        technician.weekly_goals.filter(valid_from__lte=navigation["goal_week"])
        .order_by("-valid_from")
        .first()
        if technician
        else None
    )
    suggestion = (
        technician.weekly_goals.filter(valid_from__gt=navigation["goal_week"])
        .order_by("valid_from")
        .first()
        if technician and goal_record is None and request.GET.get("semana")
        else None
    )
    if suggestion and suggestion.plates is None:
        suggestion = None
    form = TechnicianForm(
        request.POST if request.method == "POST" else None,
        initial={
            "name": technician.name if technician else "",
            "origin_region": (
                technician.origin_region_id if technician else request.GET.get("nde")
            ),
            "weekly_goal": (
                goal_record.plates
                if goal_record
                else suggestion.plates if suggestion else None
            ),
            "goal_valid_from": navigation["goal_week"],
            "revision": technician_revision(technician) if technician else "",
        },
    )
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                saved = save_technician(
                    actor=request.user,
                    name=form.cleaned_data["name"],
                    origin_region=form.cleaned_data["origin_region"],
                    technician_id=technician.pk if technician else None,
                    revision=form.cleaned_data["revision"],
                )
                # A request without the field keeps the goal; an empty field ends it.
                if "weekly_goal" in request.POST:
                    set_weekly_goal(
                        actor=request.user,
                        technician=saved,
                        plates=form.cleaned_data["weekly_goal"],
                        valid_from=form.cleaned_data["goal_valid_from"]
                        or navigation["goal_week"],
                    )
        except ValidationError as exc:
            form.add_error(None, exc)
        except IntegrityError:
            form.add_error(
                None,
                "Não foi possível salvar. Verifique se o nome já existe neste NDE e tente novamente.",
            )
        else:
            goal_message = ""
            if "weekly_goal" in request.POST:
                plates = form.cleaned_data["weekly_goal"]
                monday = week_start(
                    form.cleaned_data["goal_valid_from"] or navigation["goal_week"]
                )
                goal_message = f" Negociado: {plates if plates is not None else 'sem meta'}; válido a partir de {monday:%d/%m/%Y}."
            messages.success(
                request,
                "Técnico salvo com auditoria. Os CNPJs já vinculados herdam este nome e NDE de origem."
                + goal_message,
            )
            if navigation["panel_url"]:
                return redirect(navigation["panel_url"])
            if tax:
                return redirect(
                    f"{reverse('operations:supplier_reference_review', args=[tax])}?{urlencode({'tecnico': saved.pk})}"
                )
            return redirect(_directory_url(navigation["return_query"]))
    return render(
        request,
        "operations/technician_form.html",
        {
            "form": form,
            "technician": technician,
            "goal_changes": goal_changes(technician) if technician else [],
            "return_cnpj": tax,
            "directory_url": _directory_url(navigation["return_query"]),
            "goal_suggestion": suggestion,
            **navigation,
            "supplier_count": (
                technician.supplier_references.count() if technician else 0
            ),
        },
    )

from io import BytesIO
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from accounts.roles import is_operafrota_admin
from audits.models import AuditEvent
from suppliers.models import SupplierTechnicianReference, Technician, TechnicianAlias
from suppliers.technician_directory import directory_revision, name_key, nde_regions
from suppliers.registry import (
    STATES,
    filtered_registry,
    reference_row,
    registry_rows,
    review_reference,
)
from .forms import SupplierReferenceForm


@user_passes_test(is_operafrota_admin)
@require_http_methods(["GET"])
def supplier_registry(request):
    q, status = request.GET.get("q", "").strip(), request.GET.get("status", "")
    searched = filtered_registry(registry_rows(), q)
    rows = filtered_registry(searched, status=status)
    page = Paginator(rows, 50).get_page(request.GET.get("page"))
    return render(
        request,
        "operations/supplier_registry.html",
        {
            "page": page,
            "q": q,
            "status": status,
            "states": STATES,
            "export_query": urlencode({"q": q, "status": status}),
            "total": len(searched),
            "resolved": sum(not r.pending for r in searched),
            "pending": sum(r.pending for r in searched),
            "aliases": sum(r.aliases > 0 for r in searched),
        },
    )


@user_passes_test(is_operafrota_admin)
@require_http_methods(["GET", "POST"])
def supplier_reference_review(request, tax_id):
    row = reference_row(tax_id)
    selected = (
        row.reference.technician
        if row.reference and row.reference.technician_id
        else None
    )
    requested = request.GET.get("tecnico", "")
    if requested.isascii() and requested.isdecimal() and len(requested) < 19:
        selected = (
            Technician.objects.select_related("origin_region")
            .filter(pk=requested, origin_region__in=nde_regions())
            .first()
            or selected
        )
    region = (
        selected.origin_region
        if selected
        else (
            nde_regions().filter(code__in=row.regions).first()
            if len(row.regions) == 1
            else None
        )
    )
    if not selected and region and row.technician:
        alias = (
            TechnicianAlias.objects.select_related("technician")
            .filter(origin_region=region, name_key=name_key(row.technician))
            .first()
        )
        selected = (
            alias.technician
            if alias
            else Technician.objects.select_related("origin_region")
            .filter(origin_region=region, name_key=name_key(row.technician))
            .first()
        )
        if selected:
            region = selected.origin_region
    form = SupplierReferenceForm(
        request.POST if request.method == "POST" else None,
        initial={
            "origin_region": region.pk if region else None,
            "technician": selected.pk if selected else None,
            "reason": row.reference.reason if row.reference else "",
            "revision": row.revision,
            "directory_revision": directory_revision(),
        },
    )
    if request.method == "POST" and form.is_valid():
        try:
            review_reference(
                actor=request.user,
                tax_id=tax_id,
                technician=form.cleaned_data["technician"],
                reason=form.cleaned_data["reason"],
                revision=form.cleaned_data["revision"],
                directory_version=form.cleaned_data["directory_revision"],
            )
        except ValidationError as exc:
            form.add_error(None, exc)
            row = reference_row(tax_id)
        except IntegrityError:
            form.add_error(
                None,
                "Não foi possível salvar a referência. Nenhuma correção foi aplicada. Tente novamente.",
            )
        else:
            messages.success(
                request,
                "Técnico confirmado para este CNPJ em todo o OperaFrota. Fontes e carteiras de acesso preservadas.",
            )
            return redirect("operations:supplier_reference_review", tax_id=tax_id)
    history = []
    if row.reference:
        history = list(
            AuditEvent.objects.filter(
                content_type=ContentType.objects.get_for_model(
                    SupplierTechnicianReference
                ),
                object_id=row.reference.pk,
                action="supplier.reference.review",
            )
            .select_related("user")
            .only(
                "id",
                "created_at",
                "after",
                "user_id",
                "user__id",
                "user__first_name",
                "user__last_name",
                "user__username",
            )[:10]
        )
        for event in history:
            event.actor_name = (
                (event.user.get_full_name() or event.user.username)
                if event.user_id
                else "Autor preservado na auditoria"
            )
    return render(
        request,
        "operations/supplier_reference_review.html",
        {
            "row": row,
            "form": form,
            "history": history,
            "technician_options": [
                {"value": str(t.pk), "text": t.name, "nde": str(t.origin_region_id)}
                for t in form.fields["technician"].queryset
            ],
        },
    )


@user_passes_test(is_operafrota_admin)
@require_http_methods(["GET"])
def supplier_registry_export(request):
    rows = filtered_registry(
        registry_rows(), request.GET.get("q", ""), request.GET.get("status", "")
    )
    workbook = Workbook()
    main, sources = workbook.active, workbook.create_sheet("Fontes")
    daily = workbook.create_sheet("Importação diária")
    daily.append(
        [
            "Fornecedor",
            "CNPJ",
            "Segmento do arquivo",
            "Arquivo",
            "Aba",
            "Linhas",
            "Confirmação",
            "Técnico único na planilha",
            "Nomes na fonte",
            "Regiões na planilha",
            "Cidade",
            "UF",
            "Ramo",
        ]
    )
    main.title = "Base única"
    main.append(
        [
            "Fornecedor",
            "CNPJ",
            "Técnico de referência",
            "Situação",
            "Origem da referência",
            "Regiões",
            "Cadastros originais",
            "Grafias unificadas",
            "Última decisão",
            "Revisado por",
            "Motivo",
            "NDE de origem do técnico confirmado",
            "ID técnico confirmado",
        ]
    )
    sources.append(
        [
            "CNPJ",
            "ID cadastro original",
            "Nome considerado",
            "Grafia original",
            "Origem",
            "Arquivo de origem",
            "Data da fonte",
            "Usada na decisão automática",
            "Usuário vinculado ativo",
        ]
    )

    def append_text(sheet, values):
        sheet.append([""] * len(values))
        for column, value in enumerate(values, 1):
            cell = sheet.cell(
                sheet.max_row, column, ILLEGAL_CHARACTERS_RE.sub("", str(value or ""))
            )
            cell.data_type = "s"
            cell.number_format = "@"

    for row in rows:
        ref = row.reference
        reviewer = (
            (ref.reviewed_by.get_full_name() or ref.reviewed_by.username)
            if ref and ref.reviewed_by_id
            else "Sistema · vínculo automático" if ref else ""
        )
        append_text(
            main,
            [
                row.name,
                row.tax_id,
                row.technician,
                row.status_label,
                row.origin,
                ", ".join(row.regions),
                ", ".join(map(str, row.member_ids)),
                str(row.aliases),
                ref.technician_name if ref else "",
                reviewer,
                ref.reason if ref else "",
                ref.technician.origin_region.code if ref and ref.technician_id else "",
                str(ref.technician_id) if ref and ref.technician_id else "",
            ],
        )
        for registration in row.registrations:
            append_text(
                daily,
                [
                    registration.display_name,
                    row.tax_id,
                    registration.import_job.segment,
                    registration.import_job.original_name,
                    registration.sheet,
                    ", ".join(map(str, registration.row_numbers)),
                    str(registration.observed_at),
                    registration.technician_name,
                    ", ".join(
                        c["spelling"] for c in registration.technician_candidates
                    ),
                    ", ".join(registration.districts),
                    registration.city,
                    registration.state,
                    registration.activity_branch,
                ],
            )
        for source in row.sources:
            append_text(
                sources,
                [
                    row.tax_id,
                    source["supplier_id"],
                    source["name"],
                    source["spelling"],
                    source["label"],
                    source["file"],
                    str(source["seen_at"] or ""),
                    "Sim" if source["considered"] else "Não (histórico)",
                    (
                        "Sim"
                        if source["kind"] == "owner" and source["active"]
                        else "Não" if source["kind"] == "owner" else "Não se aplica"
                    ),
                ],
            )
    rules = workbook.create_sheet("Critérios")
    for value in [
        "Consulta ao cadastro do OperaFrota no momento do download. Um registro por CNPJ normalizado.",
        "Grafias que diferem apenas em maiúsculas, acentos ou espaços são agrupadas, sem editar as fontes.",
        "Revisões do administrador são separadas dos cadastros originais e não transferem carteiras nem permissões.",
        "O técnico confirmado no cadastro por NDE é herdado por CNPJ nas telas, filtros e relatórios do OperaFrota.",
        "Novos CNPJs válidos são cadastrados ao confirmar Importar planilha RAC/GF. A prévia não altera cadastros; campos ausentes não são inventados.",
        "Vínculos manuais ativos têm prioridade; em seguida, vínculo ativo único; conflitos sem decisão ficam pendentes.",
        "NPS anterior/legado é informativo. O nome Giancarlo Nunes importado sem vínculo exige validação porque também é padrão do código.",
        "Mudanças nas fontes sinalizam revisão pendente e preservam a referência confirmada. Editar um técnico atualiza os CNPJs vinculados.",
    ]:
        append_text(rules, [value])
    for sheet in workbook:
        sheet.sheet_view.showGridLines = False
        sheet.freeze_panes = "C2" if sheet != rules else "A2"
        if sheet != rules:
            sheet.auto_filter.ref = sheet.dimensions
        for cell in sheet[1]:
            cell.fill = PatternFill("solid", fgColor="006B3C")
            cell.font = Font(color="FFFFFF", bold=True)
        for column in range(1, sheet.max_column + 1):
            sheet.column_dimensions[get_column_letter(column)].width = (
                24 if column > 1 else 45
            )
        for cells in sheet:
            for cell in cells:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
        sheet.row_dimensions[1].height = 32
    rules.column_dimensions["A"].width = 120
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()
    response = HttpResponse(
        stream.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = (
        'attachment; filename="base-unica-fornecedores.xlsx"'
    )
    response["Cache-Control"] = "no-store"
    return response

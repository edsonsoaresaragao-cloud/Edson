import hashlib
import re
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO

from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.contrib.auth.models import User
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from openpyxl import load_workbook

from suppliers.models import NPSImportBatch, NPSResponse, NPSSnapshot
from suppliers.technician_directory import sync_technicians
from suppliers.catalog import (
    catalog_columns,
    catalog_values,
    normalized_nps_plate,
    save_catalog,
)
from vehicles.models import Region, Supplier
from .forms import WorkbookUploadForm
from accounts.roles import is_operafrota_admin as admin_only


def _workbook(uploaded_file):
    # Processa o Excel inteiramente em memoria. Evita WinError 32 no Windows.
    data = uploaded_file.read()
    return load_workbook(BytesIO(data), read_only=True, data_only=True)


def _header(ws, required):
    for number, row in enumerate(
        ws.iter_rows(min_row=1, max_row=min(15, ws.max_row), values_only=True), 1
    ):
        headers = [str(value or "").strip() for value in row]
        if set(required).issubset(set(headers)):
            return number, headers
    raise ValueError(
        "Cabecalho esperado nao encontrado nas primeiras 15 linhas. "
        f"Campos obrigatorios: {', '.join(required)}."
    )


def _first_existing(index, *names):
    for name in names:
        if name in index:
            return name
    return None


def _value(row, index, name, default=""):
    if not name or name not in index:
        return default
    pos = index[name]
    if pos >= len(row) or row[pos] is None:
        return default
    return row[pos]


def _owner_name(raw):
    return re.split(r"[/;]", str(raw or ""))[0].strip()


def _valid_owner(name):
    if not name:
        return False
    normalized = name.lower().strip()
    invalid_prefixes = ("nao e", "não é", "nao 4", "sem tecnico", "sem técnico")
    return not normalized.startswith(invalid_prefixes)


def _eligible_owners():
    return [
        user
        for user in User.objects.filter(is_active=True)
        if user.has_perm("tracking.view_episode")
    ]


def _match_user(name, candidates):
    if not name:
        return None
    tokens = [x for x in re.split(r"\s+", name.lower()) if x]
    if not tokens:
        return None
    matched = None
    for user in candidates:
        full = (user.get_full_name() or user.username).lower()
        if all(token in full for token in tokens):
            # A self-registered name is not authority to claim an imported portfolio.
            # Ambiguous names require the administrator to choose the owner manually.
            if matched is not None:
                return None
            matched = user
    return matched


def _as_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if value in (None, ""):
        return None
    text = str(value).strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d/%m/%Y %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    return None


def _tax(value):
    if isinstance(value, bool) or value is None:
        return ""
    if isinstance(value, (int, float, Decimal)):
        try:
            number = Decimal(str(value))
            if (
                not number.is_finite()
                or number != number.to_integral_value()
                or not 0 < number < 10**14
            ):
                return ""
            digits = str(int(number))
        except (ValueError, ArithmeticError):
            return ""
    else:
        text = str(value).strip()
        if not re.fullmatch(r"[0-9./\s-]+", text, flags=re.ASCII):
            return ""
        digits = re.sub(r"\D", "", text, flags=re.ASCII)
    return digits.zfill(14) if 0 < len(digits) <= 14 and int(digits) else ""


def _score(value):
    try:
        score = Decimal(str(value))
        if not score.is_finite() or score != score.to_integral_value():
            return None
    except (TypeError, ValueError, ArithmeticError):
        return None
    return int(score) if 0 <= score <= 10 else None


@user_passes_test(admin_only)
def admin_center(request):
    return render(request, "operations/admin.html")


@user_passes_test(admin_only)
def network_import(request):
    form = WorkbookUploadForm(request.POST or None, request.FILES or None)
    if form.is_valid():
        wb = None
        try:
            wb = _workbook(form.cleaned_data["file"])
            ws = wb[wb.sheetnames[0]]
            header_row, headers = _header(ws, ["DIVISIONAL", "CNPJ", "NOME_FANT"])
            index = {name: i for i, name in enumerate(headers)}
            tech_col = _first_existing(index, "TÉCNICO", "TECNICO")
            if not tech_col:
                raise ValueError("Coluna TÉCNICO/TECNICO nao encontrada.")

            created = updated = skipped = 0
            candidates = _eligible_owners()
            giancarlo = _match_user("Giancarlo Nunes", candidates)

            with transaction.atomic():
                for row in ws.iter_rows(min_row=header_row + 1, values_only=True):
                    if (
                        str(_value(row, index, "DIVISIONAL", "")).strip().upper()
                        != "NDE"
                    ):
                        continue
                    tax_id = _tax(_value(row, index, "CNPJ"))
                    if not tax_id or tax_id == "00000000000000":
                        skipped += 1
                        continue

                    district = (
                        str(_value(row, index, "DISTRITAL", "")).strip()
                        or "SEM-DISTRITO"
                    )
                    region, _ = Region.objects.get_or_create(
                        code=district, defaults={"name": district}
                    )
                    source_owner = _owner_name(_value(row, index, tech_col, ""))
                    if not _valid_owner(source_owner):
                        source_owner = "Giancarlo Nunes"

                    name = (
                        str(_value(row, index, "NOME_FANT", tax_id)).strip() or tax_id
                    )
                    supplier, is_new = Supplier.objects.get_or_create(
                        tax_id=tax_id,
                        defaults={"legal_name": name, "display_name": name},
                    )
                    supplier.display_name = name
                    supplier.legal_name = name
                    supplier.region = region
                    supplier.city = str(_value(row, index, "CIDADE", "")).strip()
                    supplier.state = str(_value(row, index, "UF", "")).strip()[:2]
                    supplier.network_status = str(
                        _value(row, index, "STATUS", "")
                    ).strip()
                    supplier.activity_branch = str(
                        _value(row, index, "RAMO_DE_ATIVIDADE", "")
                    ).strip()
                    supplier.owner_source_name = source_owner
                    supplier.last_network_sync = timezone.now()
                    supplier.activity_branch_synced_at = supplier.last_network_sync
                    if not supplier.owner_manual:
                        supplier.owner = _match_user(source_owner, candidates)
                        if supplier.owner is None and source_owner == "Giancarlo Nunes":
                            supplier.owner = giancarlo
                    supplier.save()
                    created += int(is_new)
                    updated += int(not is_new)
                sync_technicians()
                from suppliers.technician_links import reconcile_technician_links
                reconcile_technician_links(request.user)

            messages.success(
                request,
                f"Rede NDE importada. Novos: {created}; atualizados: {updated}; "
                f"ignorados: {skipped}.",
            )
            return redirect("suppliers:list")
        except Exception as exc:
            messages.error(request, f"Falha na importacao da rede: {exc}")
        finally:
            if wb is not None:
                wb.close()

    return render(
        request,
        "operations/import.html",
        {
            "form": form,
            "title": "Importar rede de fornecedores NDE",
            "help": "CNPJ é a chave. Usa o primeiro técnico antes de /. Responsáveis manuais são preservados. Técnico vazio ou inválido usa Giancarlo Nunes como referência; o vínculo exige um usuário autorizado e único com esse nome.",
        },
    )


@user_passes_test(admin_only)
def nps_import(request):
    form = WorkbookUploadForm(request.POST or None, request.FILES or None)
    if form.is_valid():
        wb = None
        try:
            wb = _workbook(form.cleaned_data["file"])
            ws = wb[wb.sheetnames[0]]
            header_row, headers = _header(
                ws,
                [
                    "Data de Resposta",
                    "Nota",
                    "Fornecedor",
                    "CNPJ Fornecedor",
                    "Comentários",
                ],
            )
            index = {name: i for i, name in enumerate(headers)}
            inserted = duplicates = invalid = suppliers_created = 0
            touched = set()
            columns = catalog_columns(index)
            catalog_updates = {}
            response_ids = set()
            candidates = _eligible_owners()

            with transaction.atomic():
                for excel_row, row in enumerate(
                    ws.iter_rows(min_row=header_row + 1, values_only=True),
                    header_row + 1,
                ):
                    tax_id = _tax(_value(row, index, "CNPJ Fornecedor"))
                    score = _score(_value(row, index, "Nota", None))
                    response_date = _as_date(
                        _value(row, index, "Data de Resposta", None)
                    )
                    if not tax_id or score is None or not response_date:
                        invalid += 1
                        continue

                    identity = catalog_values(row, columns)
                    identity["display_name"] = identity.get("display_name") or tax_id
                    supplier = Supplier.objects.filter(tax_id=tax_id).first()
                    if not supplier:
                        region_code = identity.get("district") or "SEM-DISTRITO"
                        region, _ = Region.objects.get_or_create(
                            code=region_code, defaults={"name": region_code}
                        )
                        supplier_name = identity["display_name"]
                        supplier = Supplier.objects.create(
                            tax_id=tax_id,
                            legal_name=supplier_name,
                            display_name=supplier_name[:140],
                            region=region,
                            city=identity.get("city", ""),
                            state=identity.get("state", ""),
                            owner=_match_user("Giancarlo Nunes", candidates),
                            owner_source_name="Giancarlo Nunes",
                        )
                        suppliers_created += 1

                    # Choose the most recent response in this workbook for identity fields.
                    position = (response_date, excel_row)
                    previous = catalog_updates.get(supplier.pk)
                    if previous is None or position > previous[0]:
                        catalog_updates[supplier.pk] = (position, identity)

                    ss = str(_value(row, index, "SS", "")).strip()
                    plate = str(_value(row, index, "Placa", "")).strip()[:7]
                    normalized_plate = normalized_nps_plate(
                        _value(row, index, "Placa", "")
                    )
                    comment = str(_value(row, index, "Comentários", ""))
                    unique_values = [
                        tax_id,
                        response_date.isoformat(),
                        score,
                        ss,
                        plate,
                        comment[:500],
                    ]
                    key = hashlib.sha256(
                        "|".join(map(str, unique_values)).encode("utf-8")
                    ).hexdigest()

                    response, created = NPSResponse.objects.get_or_create(
                        source_key=key,
                        defaults={
                            "supplier": supplier,
                            "response_date": response_date,
                            "score": score,
                            "comment": comment,
                            "service_order": ss,
                            "plate": plate,
                            "normalized_plate": normalized_plate,
                            "segment": str(_value(row, index, "Segmento", "")).strip(),
                            "service": str(
                                _value(row, index, "Serviço Principal", "")
                            ).strip(),
                            "survey_type": str(
                                _value(row, index, "Tipo Pesquisa", "")
                            ).strip(),
                            "origin": str(_value(row, index, "Origem", "")).strip(),
                            "cluster": str(_value(row, index, "Cluster", "")).strip(),
                        },
                    )
                    if (
                        normalized_plate
                        and response.normalized_plate != normalized_plate
                    ):
                        response.normalized_plate = normalized_plate
                        response.save(update_fields=["normalized_plate"])
                    inserted += int(created)
                    duplicates += int(not created)
                    response_ids.add(response.pk)
                    touched.add((supplier.id, response_date.replace(day=1)))

                if not response_ids:
                    raise ValueError(
                        "Nenhuma resposta válida no arquivo. A base anterior foi mantida."
                    )

                for supplier_id, period in touched:
                    qs = NPSResponse.objects.filter(
                        supplier_id=supplier_id,
                        response_date__year=period.year,
                        response_date__month=period.month,
                    )
                    total = qs.count()
                    promoters = qs.filter(score__gte=9).count()
                    neutrals = qs.filter(score__gte=7, score__lte=8).count()
                    detractors = qs.filter(score__lte=6).count()
                    nps = (
                        (
                            (Decimal(promoters - detractors) * 100) / Decimal(total)
                        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                        if total
                        else None
                    )
                    NPSSnapshot.objects.update_or_create(
                        supplier_id=supplier_id,
                        reference_period=period,
                        defaults={
                            "nps": nps,
                            "responses": total,
                            "promoters": promoters,
                            "neutrals": neutrals,
                            "detractors": detractors,
                        },
                    )

                batch = NPSImportBatch.objects.create(
                    source_name=form.cleaned_data["file"].name[:255]
                )
                batch.responses.add(*response_ids)
                save_catalog(catalog_updates, batch)
                sync_technicians()
                from suppliers.technician_links import reconcile_technician_links
                reconcile_technician_links(request.user)

            messages.success(
                request,
                f"NPS processado. Novas respostas: {inserted}; duplicadas: {duplicates}; "
                f"invalidas: {invalid}; fornecedores criados: {suppliers_created}; "
                f"fornecedores no último arquivo: {len(catalog_updates)}. "
                "A aba Fornecedores usa somente este arquivo; o histórico foi preservado.",
            )
            return redirect("suppliers:list")
        except Exception as exc:
            messages.error(request, f"Falha na importacao NPS: {exc}")
        finally:
            if wb is not None:
                wb.close()

    return render(
        request,
        "operations/import.html",
        {
            "form": form,
            "title": "Importar respostas de NPS",
            "help": "A aba Fornecedores usa somente o último arquivo NPS importado com respostas válidas, com uma linha por CNPJ. Placas conta as placas distintas desse arquivo; NPS e Respostas usam o último mês disponível de cada fornecedor no mesmo arquivo. Campos ausentes ficam sem informação. Notas 0-6 são Detratores, 7-8 Neutros e 9-10 Promotores. As visitas e os históricos anteriores são preservados. Arquivos vazios ou sem respostas válidas não substituem a base.",
        },
    )

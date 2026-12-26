"""Inspect GF stage loading without printing vehicle identifiers or changing data."""

import importlib
import json
import re
from collections import Counter


def diagnose():
    from django.test import override_settings
    from django.utils import timezone
    from imports_app.models import ImportJob
    from imports_app.services import _open
    from imports_app.vehicle_details import detail_columns
    from tracking.models import Episode
    from vehicles.filtering import search_text

    dashboard = importlib.import_module("dashboards.secondary_stages")
    report = {
        "leitor_gf_ligado_ao_painel": hasattr(dashboard, "confirmed_gf_primary_stages"),
        "somente_leitura": True,
        "escopo": "Base atual completa, sem filtros de carteira",
        "etapa_da_planilha": "Etapa Primária",
    }
    current = list(
        Episode.objects.filter(
            bi_present=True,
            closed_at__isnull=True,
            vehicle__is_deleted=False,
            vehicle__segment__in=("GF", "MEOO"),
        ).values_list(
            "vehicle__segment",
            "vehicle__plate",
            "service_order",
            "supplier__tax_id",
            "bi_primary_stage",
        )
    )
    report["acompanhamentos"] = {
        segment: {
            "placas": len(
                {plate for actual, plate, *_ in current if actual == segment}
            ),
            "ss": sum(actual == segment for actual, *_ in current),
            "ss_com_etapa_gravada": sum(
                actual == segment and bool((stage or "").strip())
                for actual, _, _, _, stage in current
            ),
        }
        for segment in ("GF", "MEOO")
    }
    job = (
        ImportJob.objects.filter(
            segment="GF", state=ImportJob.State.DONE, confirmed_at__lte=timezone.now()
        )
        .order_by("-confirmed_at", "-pk")
        .first()
    )
    report["ultima_importacao_gf"] = None
    if job:
        source = {
            "id": job.pk,
            "confirmada_em": job.confirmed_at.isoformat(),
            "segmentos": job.summary.get("segments"),
        }
        try:
            workbook, sheet, header, index, missing = _open(
                job, job.summary.get("sheet")
            )
            try:
                source["obrigatorias_ausentes"] = missing
                selected = detail_columns(index).get("primary_stage")
                source["coluna_usada_pelo_importador"] = (
                    selected + 1 if selected is not None else None
                )
                headers = (
                    next(
                        sheet.iter_rows(
                            min_row=header, max_row=header, values_only=True
                        )
                    )
                    if header
                    else []
                )
                positions = [
                    position
                    for position, name in enumerate(headers)
                    if re.sub(r"[^a-z0-9]", "", search_text(str(name or "")))
                    == "etapaprimaria"
                ]
                counts = Counter()
                for row in sheet.iter_rows(min_row=(header or 0) + 1, values_only=True):
                    for position in positions:
                        if (
                            position < len(row)
                            and row[position] is not None
                            and str(row[position]).strip()
                        ):
                            counts[position] += 1
                source["colunas_etapa_primaria"] = [
                    {"posicao": position + 1, "valores_preenchidos": counts[position]}
                    for position in positions
                ]
                source["arquivo_lido"] = True
            finally:
                workbook.close()
        except Exception as error:
            # No exception text: storage errors can contain private paths or names.
            source.update(arquivo_lido=False, erro_de_leitura=type(error).__name__)
        report["ultima_importacao_gf"] = source

    if report["leitor_gf_ligado_ao_painel"]:
        try:
            reader = importlib.import_module("imports_app.secondary_stages")
            # Re-read the source, without changing the live worker's cache.
            with override_settings(
                CACHES={
                    "default": {
                        "BACKEND": "django.core.cache.backends.dummy.DummyCache"
                    }
                }
            ):
                values = reader.confirmed_gf_primary_stages({"GF", "MEOO"})
            matches = {}
            for segment in ("GF", "MEOO"):
                pair = tax = populated = normalized_tax = 0
                for actual, plate, order, current_tax, _ in current:
                    if actual != segment:
                        continue
                    value = values.get((actual, plate, order))
                    if value is None:
                        continue
                    pair += 1
                    if isinstance(value, (tuple, list)) and len(value) == 2:
                        if value[1] == (current_tax or ""):
                            tax += 1
                            populated += bool(value[0].strip())
                        digits = re.sub(r"\D", "", current_tax or "")
                        normalized_tax += digits == value[1]
                matches[segment] = {
                    "ss_encontradas_na_fonte": pair,
                    "ss_com_cnpj_correspondente": tax,
                    "ss_com_cnpj_correspondente_sem_pontuacao": normalized_tax,
                    "ss_com_etapa_preenchida_na_fonte": populated,
                }
            report["cruzamento_do_painel"] = matches
        except Exception as error:
            report["erro_do_leitor_gf"] = type(error).__name__
    return report


def main():
    try:
        import django

        django.setup()
        from django.db import connection

        if connection.vendor == "sqlite":
            with connection.cursor() as cursor:
                cursor.execute("PRAGMA query_only = ON")
        report = diagnose()
    except Exception as error:
        report = {"somente_leitura": True, "erro_do_diagnostico": type(error).__name__}
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

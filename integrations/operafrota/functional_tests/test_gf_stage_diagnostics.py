import importlib.util
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from django.test import TestCase

from tracking.models import Episode
from . import test_monitoring_import_sync as imports
from . import test_vehicle_details as details

path = (
    Path(__file__).resolve().parents[3] / "scripts" / "diagnose-operafrota-gf-stages.py"
)
spec = importlib.util.spec_from_file_location("gf_stage_diagnostics", path)
diagnostics = importlib.util.module_from_spec(spec)
spec.loader.exec_module(diagnostics)


class GFStageDiagnosticsTests(TestCase):
    row = imports.MonitoringImportSyncTests.row
    upload = details.VehicleDetailsTests.upload
    confirm = imports.MonitoringImportSyncTests.confirm

    def setUp(self):
        imports.MonitoringImportSyncTests.setUp(self)

    def test_reports_real_source_matching_without_printing_identifiers_or_mutating_records(
        self,
    ):
        self.confirm(
            self.upload(
                [
                    self.row("GFA1A11", "SS-GF") + ["EM ANÁLISE"],
                    self.row("ASG1A11", "SS-AS", kind="MEOO") + ["PEÇAS"],
                ],
                segment="GF",
                headings=["Etapa Secundária"],
            )
        )
        Episode.objects.update(bi_primary_stage="")
        before = list(Episode.objects.order_by("pk").values())
        report = diagnostics.diagnose()
        self.assertTrue(report["leitor_gf_ligado_ao_painel"])
        self.assertEqual(
            report["ultima_importacao_gf"]["coluna_usada_pelo_importador"], 4
        )
        self.assertEqual(
            report["cruzamento_do_painel"]["GF"]["ss_com_etapa_preenchida_na_fonte"], 1
        )
        self.assertEqual(
            report["cruzamento_do_painel"]["MEOO"]["ss_com_etapa_preenchida_na_fonte"],
            1,
        )
        self.assertEqual(list(Episode.objects.order_by("pk").values()), before)
        text = json.dumps(report)
        for private in ("GFA1A11", "ASG1A11", "SS-GF", "SS-AS", "1" * 14):
            self.assertNotIn(private, text)

    def test_identifies_duplicate_headers_with_values_in_the_unselected_column(self):
        self.confirm(
            self.upload(
                [
                    self.row("GFA1A11", "SS-GF") + ["PEÇAS", None],
                ],
                segment="GF",
                headings=["Etapa Primária", "Etapa Primária"],
            )
        )
        source = diagnostics.diagnose()["ultima_importacao_gf"]
        self.assertEqual(source["coluna_usada_pelo_importador"], 10)
        self.assertEqual(
            source["colunas_etapa_primaria"],
            [
                {"posicao": 4, "valores_preenchidos": 1},
                {"posicao": 9, "valores_preenchidos": 1},
                {"posicao": 10, "valores_preenchidos": 0},
            ],
        )

    def test_reports_missing_file_without_printing_storage_paths(self):
        job = self.upload(
            [self.row("GFA1A11", "SS-GF") + ["PEÇAS"]],
            segment="GF",
            headings=["Etapa Secundária"],
        )
        self.confirm(job)
        stored_name = job.stored_file.name
        job.stored_file.delete(save=False)
        report = diagnostics.diagnose()
        self.assertFalse(report["ultima_importacao_gf"]["arquivo_lido"])
        self.assertEqual(
            report["ultima_importacao_gf"]["erro_de_leitura"], "FileNotFoundError"
        )
        self.assertNotIn(stored_name, json.dumps(report))

    def test_distinguishes_provider_mismatch_from_missing_stage_values(self):
        self.confirm(
            self.upload(
                [self.row("GFA1A11", "SS-GF") + ["PEÇAS"]],
                segment="GF",
                headings=["Etapa Secundária"],
            )
        )
        episode = Episode.objects.select_related("supplier").get()
        episode.supplier.tax_id = "2" * 14
        episode.supplier.save()
        report = diagnostics.diagnose()["cruzamento_do_painel"]["GF"]
        self.assertEqual(report["ss_encontradas_na_fonte"], 1)
        self.assertEqual(report["ss_com_cnpj_correspondente"], 0)

    def test_initialization_failure_does_not_print_private_error_text(self):
        output = io.StringIO()
        with patch("django.setup", side_effect=RuntimeError("/private/config")):
            with redirect_stdout(output):
                diagnostics.main()
        self.assertEqual(
            json.loads(output.getvalue()),
            {"somente_leitura": True, "erro_do_diagnostico": "RuntimeError"},
        )

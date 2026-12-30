import csv
from io import BytesIO, StringIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import Workbook

from corporate_access.models import CorporateIdentity
from imports_app.models import ImportJob
from tracking.models import Episode
from tracking.services import register_update


class MonitoringImportSyncTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser(
            "import_sync_admin",
            "import.sync.fixture@localiza.com",
            "Synthetic-Import-Sync-12!",
        )
        CorporateIdentity.objects.create(
            user=self.admin, email=self.admin.email, verified_at=timezone.now()
        )
        self.client.force_login(self.admin)

    def row(self, plate, service_order, supplier="1", kind="GF", region="ATUAL"):
        return [
            plate, service_order, region, "EM SERVICO", 10,
            "Oficina fixture " + supplier, supplier * 14, kind,
        ]

    def upload(self, rows, segment="GF"):
        wb = Workbook()
        ws = wb.active
        ws.title = "Base"
        ws.append([
            "Placa", "SS", "Distrital" if segment == "GF" else "Distrito",
            "Etapa Primária",
            "Tempo Parado (dias)" if segment == "GF" else "Tempo na Situação (Dias)",
            "Nome Fornecedor" if segment == "GF" else "Fornecedor",
            "CNPJ Fornecedor", "Segmento",
        ])
        for row in rows:
            ws.append(row)
        stream = BytesIO()
        wb.save(stream)
        wb.close()
        response = self.client.post(reverse("imports_app:upload"), {
            "segment": segment,
            "file": SimpleUploadedFile(
                "base-sintetica.xlsx", stream.getvalue(),
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ),
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["data"]["missing"])
        job = response.context["job"]
        self.addCleanup(job.stored_file.delete, save=False)
        self.assertEqual(job.state, ImportJob.State.PREVIEW)
        return job

    def confirm(self, job):
        response = self.client.post(reverse("imports_app:confirm", args=[job.pk]))
        self.assertRedirects(
            response, reverse("vehicles:list"), fetch_redirect_response=False
        )
        job.refresh_from_db()
        self.assertEqual(job.state, ImportJob.State.DONE)
        self.assertEqual(job.summary["ignored"], 0)

    def monitoring(self, filters=None):
        response = self.client.get(reverse("vehicles:list"), filters or {})
        self.assertEqual(response.status_code, 200)
        return response

    def keys(self, response):
        return {
            (episode.vehicle.plate, episode.service_order)
            for episode in response.context["page"].object_list
        }

    def test_confirmed_base_replaces_active_results_without_deleting_history(self):
        initial = [
            self.row("AAA1A11", "SS-ANTIGA", region="ANTIGA"),
            self.row("BBB2B22", "SS-MANTIDA", supplier="2"),
        ]
        self.confirm(self.upload(initial))
        old = Episode.objects.get(service_order="SS-ANTIGA")
        update = register_update(
            episode=old, user=self.admin, comment="Histórico que deve ser preservado"
        )
        new = self.upload([
            self.row("BBB2B22", "SS-MANTIDA", supplier="2"),
            self.row("CCC3C33", "SS-NOVA", supplier="2"),
        ])
        # Uploading a preview must not change the current monitoring portfolio.
        self.assertEqual(self.keys(self.monitoring()), {
            ("AAA1A11", "SS-ANTIGA"), ("BBB2B22", "SS-MANTIDA"),
        })
        old.refresh_from_db()
        self.assertTrue(old.bi_present)
        self.confirm(new)
        current = {("BBB2B22", "SS-MANTIDA"), ("CCC3C33", "SS-NOVA")}
        self.assertEqual(self.keys(self.monitoring()), current)
        response = self.monitoring({"fornecedor": "2" * 14})
        self.assertEqual(self.keys(response), current)
        self.assertEqual(response.context["filtered_plate_count"], 2)
        options = self.monitoring().context["filter_data"]["fields"]
        self.assertNotIn("1" * 14, {item["value"] for item in options["fornecedor"]})
        self.assertNotIn(str(old.region_id), {item["value"] for item in options["regiao"]})
        stale = self.monitoring({"fornecedor": "1" * 14})
        self.assertEqual(stale.context["page"].paginator.count, 0)
        self.assertEqual(stale.context["filtered_plate_count"], 0)
        exported = self.client.get(reverse("vehicles:export_csv"))
        rows = csv.DictReader(StringIO(exported.content.decode("utf-8-sig")))
        self.assertEqual({(row["Placa"], row["SS"]) for row in rows}, current)
        old.refresh_from_db()
        self.assertFalse(old.bi_present)
        self.assertFalse(old.is_deleted)
        self.assertIsNone(old.closed_at)
        self.assertTrue(old.updates.filter(pk=update.pk).exists())
        history = self.client.get(reverse("tracking:detail", args=[old.pk]))
        self.assertContains(history, "Histórico que deve ser preservado")
        archived = self.monitoring({"finalizada": "1"})
        self.assertIn(("AAA1A11", "SS-ANTIGA"), self.keys(archived))

    def test_returning_plate_reuses_its_episode_and_update_history(self):
        original = self.row("AAA1A11", "SS-ANTIGA")
        other = self.row("BBB2B22", "SS-MANTIDA")
        self.confirm(self.upload([original, other]))
        old = Episode.objects.get(service_order="SS-ANTIGA")
        update = register_update(episode=old, user=self.admin, comment="Contato anterior")
        self.confirm(self.upload([other]))
        self.assertNotIn(("AAA1A11", "SS-ANTIGA"), self.keys(self.monitoring()))
        self.confirm(self.upload([original, other]))
        old.refresh_from_db()
        self.assertTrue(old.bi_present)
        self.assertEqual(Episode.objects.get(service_order="SS-ANTIGA").pk, old.pk)
        self.assertEqual(Episode.objects.filter(service_order="SS-ANTIGA").count(), 1)
        self.assertTrue(old.updates.filter(pk=update.pk).exists())
        self.assertIn(("AAA1A11", "SS-ANTIGA"), self.keys(self.monitoring()))

    def test_missing_service_order_disappears_even_if_the_plate_remains(self):
        self.confirm(self.upload([
            self.row("AAA1A11", "SS-ANTIGA"),
            self.row("AAA1A11", "SS-ATUAL"),
        ]))
        self.confirm(self.upload([self.row("AAA1A11", "SS-ATUAL")]))
        response = self.monitoring({"fornecedor": "1" * 14})
        self.assertEqual(self.keys(response), {("AAA1A11", "SS-ATUAL")})
        self.assertEqual(response.context["filtered_plate_count"], 1)
        self.assertFalse(Episode.objects.get(service_order="SS-ANTIGA").bi_present)

    def test_gf_meoo_and_rac_import_scopes_stay_independent(self):
        gf = self.row("AAA1A11", "GF-ANTIGA")
        meoo = self.row("MMM1M11", "MEOO-ANTIGA", kind="MEOO")
        rac = self.row("RRR1R11", "RAC-ANTIGA", kind="RAC")
        kept_rac = self.row("RRR2R22", "RAC-MANTIDA", kind="RAC")
        self.confirm(self.upload([gf, meoo]))
        self.confirm(self.upload([rac, kept_rac], "RAC"))
        new_rac = self.row("RRR3R33", "RAC-NOVA", kind="RAC")
        self.confirm(self.upload([kept_rac, new_rac], "RAC"))
        self.assertEqual(self.keys(self.monitoring()), {
            ("AAA1A11", "GF-ANTIGA"), ("MMM1M11", "MEOO-ANTIGA"),
            ("RRR2R22", "RAC-MANTIDA"), ("RRR3R33", "RAC-NOVA"),
        })
        self.confirm(self.upload([
            self.row("BBB2B22", "GF-NOVA"),
            self.row("MMM2M22", "MEOO-NOVA", kind="MEOO"),
        ]))
        self.assertEqual(self.keys(self.monitoring()), {
            ("BBB2B22", "GF-NOVA"), ("MMM2M22", "MEOO-NOVA"),
            ("RRR2R22", "RAC-MANTIDA"), ("RRR3R33", "RAC-NOVA"),
        })

    def test_empty_import_cannot_remove_the_current_monitoring_base(self):
        self.confirm(self.upload([self.row("AAA1A11", "SS-MANTIDA")]))
        empty = self.upload([])
        response = self.client.post(reverse("imports_app:confirm", args=[empty.pk]), follow=True)
        self.assertContains(response, "Nenhuma placa válida encontrada")
        self.assertEqual(response.redirect_chain[-1][0], reverse("imports_app:upload"))
        self.assertEqual(self.keys(self.monitoring()), {("AAA1A11", "SS-MANTIDA")})
        self.assertTrue(Episode.objects.get(service_order="SS-MANTIDA").bi_present)
        empty.refresh_from_db()
        self.assertEqual(empty.state, ImportJob.State.PREVIEW)

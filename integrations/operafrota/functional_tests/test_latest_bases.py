from datetime import datetime, time, timedelta
from io import BytesIO, StringIO
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import Workbook

from imports_app.models import ImportJob
from imports_app.recovery import refresh_saved_bases
from tracking.models import DailySnapshot, DailySnapshotItem, Episode
from vehicles.branches import (
    BRANCH_ORDER,
    branch_key,
    branch_label,
    update_activity_branch,
)
from vehicles.models import Supplier
from . import test_monitoring_import_sync as fixtures


class LatestBasesTests(TestCase):
    row = fixtures.MonitoringImportSyncTests.row
    confirm = fixtures.MonitoringImportSyncTests.confirm

    def setUp(self):
        fixtures.MonitoringImportSyncTests.setUp(self)
        self.day = timezone.localdate(timezone.now() - timedelta(hours=1))

    def upload(self, rows, segment="GF", branch_header="Ramo de Atividade"):
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Base"
        sheet.append(
            [
                "Placa",
                "SS",
                "Distrital" if segment == "GF" else "Distrito",
                "Etapa Primária",
                (
                    "Tempo Parado (dias)"
                    if segment == "GF"
                    else "Tempo na Situação (Dias)"
                ),
                "Nome Fornecedor" if segment == "GF" else "Fornecedor",
                "CNPJ Fornecedor",
                "Segmento",
                branch_header,
            ]
        )
        for row in rows:
            sheet.append(row)
        stream = BytesIO()
        workbook.save(stream)
        workbook.close()
        response = self.client.post(
            reverse("imports_app:upload"),
            {
                "segment": segment,
                "file": SimpleUploadedFile(
                    "base-ramo-sintetica.xlsx", stream.getvalue()
                ),
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["data"]["missing"])
        job = response.context["job"]
        self.addCleanup(job.stored_file.delete, save=False)
        return job

    def send(
        self,
        rows,
        day=None,
        sequence=1,
        segment="GF",
        branch_header="Ramo de Atividade",
    ):
        day = day or self.day
        observed = timezone.make_aware(datetime.combine(day, time.min)) + timedelta(
            minutes=sequence
        )
        with patch("imports_app.services.timezone.localdate", return_value=day):
            job = self.upload(rows, segment, branch_header)
            self.confirm(job)
        # Keep HTTP session time real; only the saved source date belongs in the past.
        Supplier.objects.filter(activity_branch_synced_at=job.confirmed_at).update(
            activity_branch_synced_at=observed
        )
        ImportJob.objects.filter(pk=job.pk).update(confirmed_at=observed)
        job.confirmed_at = observed
        return job

    def item(self, plate, supplier="1", kind="GF", branch="Mecânica", region="ATUAL"):
        return self.row(
            plate, "SS-" + plate, supplier=supplier, kind=kind, region=region
        ) + [branch]

    def legacy(self):
        DailySnapshot.objects.update(attribution_captured=False)
        DailySnapshotItem.objects.update(region=None, supplier=None)

    def records(self, response):
        return {
            (region["id"], row["supplier"].tax_id if row["supplier"] else None): row
            for region in response.context["region_groups"]
            for branch in region["branches"].values()
            for row in branch["rows"]
        }

    def test_recovers_previous_files_and_transfers_without_changing_current_episodes(
        self,
    ):
        before = self.day - timedelta(days=3)
        self.send(
            [self.item("AAA1A11", supplier="2"), self.item("BBB2B22", supplier="2")],
            before,
        )
        self.send([self.item("AAA1A11"), self.item("CCC3C33")])
        self.legacy()
        episodes = list(
            Episode.objects.values("pk", "supplier_id", "bi_present", "region_id")
        )
        stocks = list(DailySnapshot.objects.values("pk", "stock", "entries", "exits"))
        result = refresh_saved_bases()
        self.assertEqual(result["restored"], 2)
        self.assertEqual(result["unavailable"], 0)
        self.assertEqual(
            episodes,
            list(
                Episode.objects.values("pk", "supplier_id", "bi_present", "region_id")
            ),
        )
        self.assertEqual(
            stocks,
            list(DailySnapshot.objects.values("pk", "stock", "entries", "exits")),
        )
        old_item = DailySnapshotItem.objects.get(
            snapshot__snapshot_date=before, plate="AAA1A11"
        )
        self.assertEqual(old_item.supplier.tax_id, "2" * 14)
        response = self.client.get(reverse("suppliers:board"))
        rows = list(self.records(response).values())
        current = next(row for row in rows if row["supplier"].tax_id == "1" * 14)
        departed = next(row for row in rows if row["supplier"].tax_id == "2" * 14)
        self.assertEqual(current["movement"], {"added": 2, "removed": 0})
        self.assertEqual(departed["movement"], {"added": 0, "removed": 2})
        self.assertEqual(refresh_saved_bases()["restored"], 0)

    def test_last_upload_of_the_day_is_compared_with_the_previous_date(self):
        self.send([self.item("AAA1A11")], self.day - timedelta(days=1))
        self.send([self.item("BBB2B22")], sequence=1)
        self.send([self.item("CCC3C33"), self.item("DDD4D44")], sequence=2)
        self.legacy()
        result = refresh_saved_bases()
        self.assertEqual(result["restored"], 2)
        self.assertEqual(DailySnapshot.objects.count(), 2)
        response = self.client.get(reverse("suppliers:board"))
        self.assertEqual(response.context["total_plates"], 2)
        row = next(row for row in self.records(response).values() if row["total"])
        self.assertEqual(row["movement"], {"added": 2, "removed": 1})
        self.assertEqual(
            set(
                DailySnapshot.objects.latest("snapshot_date").items.values_list(
                    "plate", flat=True
                )
            ),
            {"CCC3C33", "DDD4D44"},
        )

    def test_mixed_subscription_uses_its_own_last_applicable_file(self):
        old = self.day - timedelta(days=1)
        for day in (old, self.day):
            self.send(
                [self.item("AAA1A11"), self.item("MMM1M11", kind="ASSINATURA")], day
            )
            self.send([self.item("RRR1R11", kind="RAC")], day, segment="RAC")
        self.send([self.item("BBB2B22")], sequence=3)
        self.legacy()
        self.assertEqual(refresh_saved_bases()["restored"], 6)
        response = self.client.get(reverse("suppliers:board"))
        self.assertEqual(
            response.context["segment_totals"], {"RAC": 1, "GF": 1, "ASSINATURA": 1}
        )
        row = next(row for row in self.records(response).values() if row["total"])
        self.assertEqual(row["movement"], {"added": 1, "removed": 1})

    def test_missing_latest_file_never_falls_back_to_an_older_same_day_file(self):
        self.send([self.item("AAA1A11")], sequence=1)
        latest = self.send([self.item("BBB2B22")], sequence=2)
        self.legacy()
        latest.stored_file.delete(save=False)
        result = refresh_saved_bases()
        self.assertEqual(result["restored"], 0)
        self.assertEqual(result["unavailable"], 1)
        self.assertFalse(DailySnapshot.objects.get().attribution_captured)

    def test_mismatched_stock_does_not_rewrite_saved_history(self):
        self.send([self.item("AAA1A11")])
        self.legacy()
        base = DailySnapshot.objects.get()
        base.stock = 9
        base.save()
        self.assertEqual(refresh_saved_bases()["restored"], 0)
        base.refresh_from_db()
        self.assertFalse(base.attribution_captured)
        self.assertEqual(base.stock, 9)
        self.assertIsNone(base.items.get().region_id)

    def test_can_restore_aggregate_only_base_from_the_matching_original_file(self):
        self.send([self.item("AAA1A11")])
        self.legacy()
        DailySnapshotItem.objects.all().delete()
        self.assertEqual(refresh_saved_bases()["restored"], 1)
        self.assertEqual(DailySnapshotItem.objects.get().plate, "AAA1A11")

    def test_latest_sheet_branch_wins_and_preview_does_not_change_it(self):
        old = self.day - timedelta(days=1)
        self.send([self.item("AAA1A11", branch="Mecânica")], old)
        latest = self.send(
            [self.item("AAA1A11", branch="Serviço de Vidro")],
            branch_header="RAMO_DE_ATIVIDADE",
        )
        supplier = Supplier.objects.get()
        self.assertEqual(supplier.activity_branch, "Serviço de Vidro")
        self.assertEqual(supplier.activity_branch_synced_at, latest.confirmed_at)
        preview = self.upload([self.item("AAA1A11", branch="CHAVEIRO")])
        self.assertEqual(preview.state, ImportJob.State.PREVIEW)
        refresh_saved_bases()
        supplier.refresh_from_db()
        self.assertEqual(supplier.activity_branch, "Serviço de Vidro")
        response = self.client.get(reverse("suppliers:board"), {"ramo": "vidros"})
        self.assertEqual(response.context["total_plates"], 1)
        self.assertContains(response, "SERVIÇO DE VIDRO")

    def test_recovery_updates_legacy_branch_without_overriding_newer_network(self):
        job = self.send([self.item("AAA1A11", branch="FUNILARIA/PINTURA")])
        Supplier.objects.update(activity_branch="", activity_branch_synced_at=None)
        self.assertEqual(refresh_saved_bases()["branches"], 1)
        supplier = Supplier.objects.get()
        self.assertEqual(supplier.activity_branch, "FUNILARIA/PINTURA")
        supplier.activity_branch = "CHAVEIRO"
        supplier.last_network_sync = job.confirmed_at + timedelta(minutes=1)
        supplier.save()
        self.assertEqual(refresh_saved_bases()["branches"], 0)
        supplier.refresh_from_db()
        self.assertEqual(supplier.activity_branch, "CHAVEIRO")

    def test_priority_branches_and_supplier_total_descending(self):
        rows = [self.item("PRI0A00", supplier="1", branch="CHAVEIRO")]
        for index, branch in enumerate(reversed(BRANCH_ORDER[:-1]), 2):
            rows.append(self.item(f"PRI{index}A00", supplier=str(index), branch=branch))
        rows.extend(
            [self.item("TOP1A11", supplier="8"), self.item("TOP2B22", supplier="8")]
        )
        self.send(rows)
        response = self.client.get(reverse("suppliers:board"))
        branches = list(response.context["region_groups"][0]["branches"].values())
        self.assertEqual([branch["name"] for branch in branches], list(BRANCH_ORDER))
        mechanics = next(
            branch for branch in branches if branch["name"] == "OFICINA MECANICA"
        )
        self.assertEqual([row["total"] for row in mechanics["rows"]], [2, 1])
        self.assertEqual(
            response.context["branches"][0][0], branch_key(BRANCH_ORDER[0])
        )
        self.assertEqual(branch_label("OFICINA MECÂNICA"), "OFICINA MECANICA")
        self.assertNotContains(response, "Movimentação entre bases")
        self.assertNotContains(response, "sem comparação completa")
        self.assertNotContains(response, "“Sem comparação”")

    def test_recovery_command_is_safe_to_repeat_and_prints_no_supplier_data(self):
        self.send([self.item("AAA1A11")])
        self.legacy()
        output = StringIO()
        call_command("operafrota_refresh_bases", stdout=output)
        self.assertIn("Bases recuperadas: 1", output.getvalue())
        self.assertNotIn("AAA1A11", output.getvalue())
        self.assertNotIn("1" * 14, output.getvalue())
        call_command("operafrota_refresh_bases", stdout=StringIO())

    def test_stale_supplier_object_cannot_override_a_newer_source(self):
        job = self.send([self.item("AAA1A11", branch="Mecânica")])
        stale = Supplier.objects.get()
        newer = job.confirmed_at + timedelta(minutes=1)
        Supplier.objects.filter(pk=stale.pk).update(
            activity_branch="CHAVEIRO", activity_branch_synced_at=newer
        )
        self.assertFalse(update_activity_branch(stale, "Mecânica", job.confirmed_at))
        self.assertEqual(Supplier.objects.get().activity_branch, "CHAVEIRO")

    def test_subscription_branch_comes_from_its_last_applicable_mixed_sheet(self):
        self.send(
            [self.item("MMM1M11", supplier="2", kind="ASSINATURA", branch="VIDROS")],
            self.day - timedelta(days=1),
        )
        self.send([self.item("AAA1A11", branch="OFICINA MECANICA")])
        Supplier.objects.update(activity_branch="", activity_branch_synced_at=None)
        refresh_saved_bases()
        self.assertEqual(
            Supplier.objects.get(tax_id="2" * 14).activity_branch, "VIDROS"
        )

    def test_blank_branch_column_preserves_last_known_branch(self):
        self.send([self.item("AAA1A11", branch="CHAVEIRO")], sequence=1)
        self.send([self.item("AAA1A11", branch="")], sequence=2)
        self.assertEqual(Supplier.objects.get().activity_branch, "CHAVEIRO")

    def test_future_base_is_not_used_in_the_current_comparison(self):
        self.send([self.item("AAA1A11")], self.day - timedelta(days=1))
        self.send([self.item("BBB2B22")])
        DailySnapshot.objects.create(
            segment="GF",
            snapshot_date=timezone.localdate() + timedelta(days=1),
            stock=999,
            attribution_captured=False,
        )
        response = self.client.get(reverse("suppliers:board"))
        row = next(row for row in self.records(response).values() if row["total"])
        self.assertEqual(row["movement"], {"added": 1, "removed": 1})
        self.assertEqual(response.context["comparison_bases"][0]["current"], self.day)

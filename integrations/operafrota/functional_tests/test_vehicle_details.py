from datetime import timedelta
from io import BytesIO
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from openpyxl import Workbook

from imports_app.recovery import refresh_saved_bases
from tracking.models import Episode
from tracking.services import register_update
from vehicles.models import Supplier, Vehicle
from . import test_monitoring_import_sync as fixtures


class VehicleDetailsTests(TestCase):
    row = fixtures.MonitoringImportSyncTests.row
    confirm = fixtures.MonitoringImportSyncTests.confirm

    def setUp(self):
        fixtures.MonitoringImportSyncTests.setUp(self)

    def upload(self, rows, segment="RAC", optional=True, headings=None):
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Base"
        sheet.append(
            [
                "Placa",
                "SS",
                "Distrito" if segment == "RAC" else "Distrital",
                "Etapa Primária",
                (
                    "Tempo na Situação (Dias)"
                    if segment == "RAC"
                    else "Tempo Parado (dias)"
                ),
                "Fornecedor" if segment == "RAC" else "Nome Fornecedor",
                "CNPJ Fornecedor",
                "Segmento",
            ]
            + (headings or ["Modelo", "Situação", "Teve Reboque?"] if optional else [])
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
                    "veiculos-sinteticos.xlsx", stream.getvalue()
                ),
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["data"]["missing"])
        job = response.context["job"]
        self.addCleanup(job.stored_file.delete, save=False)
        return job

    def item(
        self,
        plate="RAC1A11",
        model="HYUNDAI HB20S 1.0 TURBO",
        code=24,
        tow="S",
        kind="RAC",
    ):
        return self.row(plate, "SS-" + plate, kind=kind) + [model, code, tow]

    def monitoring(self, **params):
        response = self.client.get(reverse("vehicles:list"), params)
        self.assertEqual(response.status_code, 200)
        return response

    def test_dashboard_omits_removed_stage_charts_without_altering_legacy_data(self):
        job = self.upload([self.item("GFA1A11", kind="GF")], segment="GF")
        self.confirm(job)
        Episode.objects.update(
            bi_primary_stage="PRIMÁRIA LEGADA", bi_secondary_stage="SECUNDÁRIA LEGADA"
        )
        before = list(Episode.objects.values())
        with patch.object(
            job.stored_file.storage,
            "open",
            side_effect=AssertionError("O painel não deve reabrir a planilha"),
        ) as opened:
            response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        opened.assert_not_called()
        self.assertContains(response, "Criticidade da carteira")
        self.assertNotContains(response, "data-secondary-stage-group")
        self.assertNotContains(response, "dashboard-secondary-stages.css")
        self.assertEqual(list(Episode.objects.values()), before)

    def test_legacy_stage_values_survive_new_import_and_vehicle_metadata_recovery(self):
        self.confirm(self.upload([self.item()]))
        Episode.objects.update(
            bi_primary_stage="PRIMÁRIA LEGADA", bi_secondary_stage="SECUNDÁRIA LEGADA"
        )
        self.confirm(
            self.upload([self.item(model="FIAT ARGO DRIVE 1.0", code=26, tow="N")])
        )
        episode = Episode.objects.get()
        self.assertEqual(
            (episode.bi_primary_stage, episode.bi_secondary_stage),
            ("PRIMÁRIA LEGADA", "SECUNDÁRIA LEGADA"),
        )
        Episode.objects.update(bi_vehicle_status="", bi_tow=None)
        Vehicle.objects.update(model="")
        self.assertEqual(refresh_saved_bases()["vehicle_details"], 1)
        episode.refresh_from_db()
        episode.vehicle.refresh_from_db()
        self.assertEqual(episode.bi_vehicle_status, "26")
        self.assertFalse(episode.bi_tow)
        self.assertEqual(episode.vehicle.model, "FIAT ARGO DRIVE 1.0")
        self.assertEqual(
            (episode.bi_primary_stage, episode.bi_secondary_stage),
            ("PRIMÁRIA LEGADA", "SECUNDÁRIA LEGADA"),
        )

    def test_five_vehicle_codes_and_only_yes_tow_markers_are_imported(self):
        codes = [24, 26.0, "34", "36.0", "87 - oficina"]
        flags = ["SIM", "NÃO", None, " sim ", False]
        rows = [
            self.item(f"RAC{index}A00", code=code, tow=flag)
            for index, (code, flag) in enumerate(zip(codes, flags))
        ]
        self.confirm(self.upload(rows))
        response = self.monitoring()
        self.assertContains(response, "Placa / Modelo")
        self.assertContains(response, "data-vehicle-status", count=5)
        self.assertContains(response, "data-vehicle-tow", count=2)
        for episode in response.context["page"]:
            self.assertEqual(len(episode.vehicle.model[:10]), 10)
            self.assertContains(
                response,
                f'<small class="vehicle-model" title="{episode.vehicle.model}">{episode.vehicle.model[:10]}</small>',
                html=True,
            )
            self.assertNotContains(response, episode.service_order)
        self.assertEqual(
            set(Episode.objects.values_list("bi_vehicle_status", flat=True)),
            {"24", "26", "34", "36", "87"},
        )
        self.assertEqual(
            self.monitoring(q="SS-RAC2A00").context["page"].paginator.count, 1
        )

    def test_preview_preserves_existing_values_and_confirmation_refreshes_them(self):
        self.confirm(self.upload([self.item()]))
        preview = self.upload([self.item(model="FIAT ARGO DRIVE", code=26, tow="NÃO")])
        episode = Episode.objects.select_related("vehicle").get()
        self.assertEqual(episode.vehicle.model, "HYUNDAI HB20S 1.0 TURBO")
        self.assertTrue(episode.bi_tow)
        self.confirm(preview)
        episode.refresh_from_db()
        episode.vehicle.refresh_from_db()
        self.assertEqual(episode.vehicle.model, "FIAT ARGO DRIVE")
        self.assertEqual(episode.bi_vehicle_status, "26")
        self.assertFalse(episode.bi_tow)
        self.assertNotContains(self.monitoring(), "data-vehicle-tow")

    def test_optional_missing_fields_clear_unknown_flags_and_keep_known_model(self):
        self.confirm(self.upload([self.item()]))
        self.confirm(
            self.upload([self.row("RAC1A11", "SS-RAC1A11", kind="RAC")], optional=False)
        )
        episode = Episode.objects.select_related("vehicle").get()
        self.assertEqual(episode.vehicle.model, "HYUNDAI HB20S 1.0 TURBO")
        self.assertEqual(episode.bi_vehicle_status, "")
        self.assertIsNone(episode.bi_tow)
        response = self.monitoring()
        self.assertNotContains(response, "data-vehicle-status")
        self.assertNotContains(response, "data-vehicle-tow")

    def test_column_aliases_and_codes_do_not_confuse_the_service_stage(self):
        self.confirm(
            self.upload(
                [self.item(code=87.0, tow=True)],
                headings=["Modelo Veículo", "SITUAÇÃO_DO_VEÍCULO", "TEVE_REBOQUE"],
            )
        )
        episode = Episode.objects.get()
        self.assertEqual(episode.bi_vehicle_status, "87")
        self.assertEqual(episode.status.name, "EM SERVICO")
        self.assertTrue(episode.bi_tow)
        rows = [
            self.item(f"INV{index}A00", code=value, tow="-")
            for index, value in enumerate(["EM SERVICO", 24.5, "2026"])
        ]
        self.confirm(self.upload(rows))
        self.assertNotContains(self.monitoring(), "data-vehicle-status")

    def test_model_display_applies_to_gf_and_subscription_with_safe_text(self):
        self.confirm(
            self.upload(
                [
                    self.item("GFA1A11", model="Ford Ka", kind="GF", tow="NÃO"),
                    self.item(
                        "ASG1A11",
                        model='<img src=x onerror="alert(1)">',
                        kind="ASSINATURA",
                        tow="",
                    ),
                ],
                segment="GF",
            )
        )
        response = self.monitoring()
        self.assertContains(response, ">Ford Ka</small>")
        self.assertContains(response, "&lt;img src=x")
        self.assertNotContains(response, "<img src=x")
        self.assertNotContains(response, "data-vehicle-status")

    def test_had_tow_column_controls_the_marker_even_with_conflicting_tow_columns(
        self,
    ):
        rows = [
            self.item(f"TST{index}A00", code=26, tow=other) + [pending, had_tow]
            for index, (other, pending, had_tow) in enumerate(
                [
                    ("N", "N", "S"),
                    ("S", "S", "N"),
                    ("S", "S", None),
                ]
            )
        ]
        self.confirm(
            self.upload(
                rows,
                headings=[
                    "Modelo",
                    "Situação",
                    "REBOQUE",
                    "Pendente Reboque",
                    "Teve Reboque?",
                ],
            )
        )
        values = list(
            Episode.objects.order_by("vehicle__plate").values_list("bi_tow", flat=True)
        )
        self.assertEqual(values, [True, False, None])
        self.assertContains(self.monitoring(), "data-vehicle-tow", count=1)
        # Correct cached values from the current saved workbook as well.
        Episode.objects.update(bi_tow=False)
        refresh_saved_bases()
        self.assertEqual(
            list(
                Episode.objects.order_by("vehicle__plate").values_list(
                    "bi_tow", flat=True
                )
            ),
            [True, False, None],
        )

    def test_other_tow_columns_do_not_mark_a_vehicle_without_had_tow(self):
        self.confirm(
            self.upload(
                [self.item(code=26, tow="S") + ["S"]],
                headings=["Modelo", "Situação", "REBOQUE", "PENDENTE_REBOQUE"],
            )
        )
        self.assertIsNone(Episode.objects.get().bi_tow)
        self.assertNotContains(self.monitoring(), "data-vehicle-tow")

    def test_latest_confirmed_had_tow_value_replaces_the_previous_sheet(self):
        self.confirm(self.upload([self.item(code=26, tow="S")]))
        for value, expected in (("N", False), ("S", True)):
            with self.subTest(value=value):
                current = self.upload(
                    [self.item(code=26, tow=value)],
                    headings=["Modelo", "Situação", " TEVE REBOQUE? "],
                )
                self.confirm(current)
                self.assertEqual(Episode.objects.get().bi_tow, expected)
                Episode.objects.update(bi_tow=not expected)
                refresh_saved_bases()
                episode = Episode.objects.get()
                self.assertEqual(episode.bi_last_sync, current.confirmed_at)
                self.assertEqual(episode.bi_tow, expected)
                self.assertContains(
                    self.monitoring(), "data-vehicle-tow", count=int(expected)
                )

    def test_had_tow_in_column_ad_displays_s_next_to_situation_26(self):
        headings = (
            ["Modelo", "Situação"]
            + [f"Extra {i}" for i in range(19)]
            + ["Teve Reboque?"]
        )
        rows = [
            self.item(plate, code=26)[:-1] + [None] * 19 + [value]
            for plate, value in (("TXU4B49", "S"), ("NAO1A11", "N"), ("VAZ1A11", ""))
        ]
        self.confirm(self.upload(rows, headings=headings))
        self.assertEqual(
            dict(Episode.objects.values_list("vehicle__plate", "bi_tow")),
            {"TXU4B49": True, "NAO1A11": False, "VAZ1A11": None},
        )
        response = self.monitoring(q="TXU4B49")
        self.assertContains(
            response,
            '<span class="badge text-bg-light border" data-vehicle-status '
            'title="Situação do veículo" aria-label="Situação do veículo: 26">26</span>'
            '<span class="badge severity-medium" data-vehicle-tow>REBOQUE</span>',
        )

    def test_saved_current_file_restores_existing_metadata_without_touching_history(
        self,
    ):
        self.confirm(self.upload([self.item()]))
        episode = Episode.objects.get()
        update = register_update(
            episode=episode, user=self.admin, comment="Contato preservado"
        )
        episode.refresh_from_db()
        last_update = episode.last_update_at
        Episode.objects.filter(pk=episode.pk).update(bi_vehicle_status="", bi_tow=None)
        Vehicle.objects.update(model="")
        result = refresh_saved_bases()
        self.assertEqual(result["vehicle_details"], 1)
        episode.refresh_from_db()
        episode.vehicle.refresh_from_db()
        self.assertEqual(episode.bi_vehicle_status, "24")
        self.assertTrue(episode.bi_tow)
        self.assertEqual(episode.vehicle.model, "HYUNDAI HB20S 1.0 TURBO")
        self.assertEqual(episode.last_update_at, last_update)
        self.assertTrue(episode.updates.filter(pk=update.pk).exists())
        self.assertEqual(refresh_saved_bases()["vehicle_details"], 0)

    def test_recovery_only_changes_current_records_matching_the_source_timestamp_and_supplier(
        self,
    ):
        job = self.upload([self.item(f"RAC{index}A00") for index in range(4)])
        self.confirm(job)
        episodes = list(Episode.objects.order_by("vehicle__plate"))
        Episode.objects.update(bi_vehicle_status="", bi_tow=None)
        Vehicle.objects.update(model="")
        Episode.objects.filter(pk=episodes[1].pk).update(bi_present=False)
        Episode.objects.filter(pk=episodes[2].pk).update(
            bi_last_sync=job.confirmed_at + timedelta(seconds=1)
        )
        other = Supplier.objects.create(
            tax_id="2" * 14, legal_name="Outra oficina", display_name="Outra oficina"
        )
        Episode.objects.filter(pk=episodes[3].pk).update(supplier=other)
        self.assertEqual(refresh_saved_bases()["vehicle_details"], 1)
        for index, episode in enumerate(episodes):
            episode.refresh_from_db()
            self.assertEqual(episode.bi_vehicle_status, "24" if index == 0 else "")

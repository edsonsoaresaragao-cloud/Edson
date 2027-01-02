"""Daily XLSX registration, provenance and inherited names with synthetic data only."""

import hashlib
from datetime import timedelta
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import Workbook, load_workbook

from accounts.access import visible_episodes, visible_suppliers
from audits.models import AuditEvent
from imports_app.models import ImportJob
from imports_app.services import confirm
from imports_app.supplier_sync import SupplierRecords, save_supplier_sources
from suppliers.models import (
    SupplierImportSource,
    SupplierTechnicianReference,
    Technician,
)
from suppliers.registry import reference_row
from suppliers.technician_directory import directory_revision, name_key, save_technician
from tracking.models import Episode
from vehicles.models import Region, Supplier, Vehicle
from vehicles.technicians import with_technician_names
from . import test_operations as fixtures

TAX = "01234567000189"
OTHER = "23456789000188"
TECH = "Clara Sílva"


class AutomaticSupplierImportTests(TestCase):
    def setUp(self):
        fixtures.OperationsTests.setUp(self)

    def row(
        self,
        plate="AUT1A23",
        tax=TAX,
        name="Oficina da planilha",
        technician=TECH,
        region="NDE3",
        kind="GF",
    ):
        return [
            plate,
            "SS-" + plate,
            region,
            "EM SERVIÇO",
            10,
            name,
            tax,
            kind,
            "Fortaleza",
            "CE",
            technician,
            "Mecânica",
        ]

    def upload(
        self,
        rows,
        segment="GF",
        technician_header="Técnico Responsável",
        name="fonte-diaria-sintetica.xlsx",
    ):
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Dados da operação"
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
                "Cidade",
                "UF",
                technician_header,
                "Ramo de atividade",
            ]
        )
        for row in rows:
            sheet.append(row)
            for column in (6, 11):
                cell = sheet.cell(sheet.max_row, column)
                if isinstance(cell.value, str):
                    cell.data_type = "s"
        stream = BytesIO()
        workbook.save(stream)
        workbook.close()
        response = self.client.post(
            reverse("imports_app:upload"),
            {"segment": segment, "file": SimpleUploadedFile(name, stream.getvalue())},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["data"]["missing"])
        job = response.context["job"]
        self.addCleanup(job.stored_file.delete, save=False)
        return job, response

    def finish(self, job):
        response = self.client.post(reverse("imports_app:confirm", args=[job.pk]))
        self.assertRedirects(
            response, reverse("vehicles:list"), fetch_redirect_response=False
        )
        job.refresh_from_db()
        self.assertEqual(job.state, ImportJob.State.DONE)
        return job.summary

    def checksum(self, job):
        job.stored_file.open("rb")
        try:
            return hashlib.sha256(job.stored_file.read()).hexdigest()
        finally:
            job.stored_file.close()

    def test_preview_counts_distinct_new_cnpjs_and_does_not_write_supplier_directory_or_history(
        self,
    ):
        Supplier.objects.create(
            tax_id=OTHER, display_name="Já cadastrado", legal_name="Já cadastrado"
        )
        before = list(Supplier.objects.values())
        job, page = self.upload(
            [
                self.row(),
                self.row("AUT2B34", tax="01.234.567/0001-89"),
                self.row("AUT3C45", tax=OTHER),
            ]
        )
        self.assertEqual(page.context["data"]["new_suppliers"], 1)
        self.assertEqual(page.context["data"]["existing_suppliers"], 1)
        self.assertContains(page, "Novos CNPJs: 1")
        self.assertEqual(list(Supplier.objects.values()), before)
        self.assertFalse(SupplierImportSource.objects.exists())
        self.assertFalse(Technician.objects.exists())
        self.assertFalse(AuditEvent.objects.exists())
        self.assertFalse(Episode.objects.exists())
        self.assertEqual(job.state, ImportJob.State.PREVIEW)

    def test_gf_subscription_and_rac_register_once_with_full_metadata_and_original_file_preserved(
        self,
    ):
        first, _ = self.upload([self.row(), self.row("AUT2B34", kind="ASSINATURA")])
        checksum = self.checksum(first)
        summary = self.finish(first)
        self.assertEqual(summary["suppliers_created"], 1)
        supplier = Supplier.objects.get(tax_id=TAX)
        self.assertEqual(
            (
                supplier.display_name,
                supplier.city,
                supplier.state,
                supplier.region.code,
            ),
            ("Oficina da planilha", "Fortaleza", "CE", "NDE3"),
        )
        self.assertIsNone(supplier.owner_id)
        self.assertEqual(supplier.owner_source_name, "")
        self.assertEqual(
            set(Episode.objects.values_list("vehicle__segment", flat=True)),
            {"GF", "MEOO"},
        )
        source = SupplierImportSource.objects.get()
        self.assertEqual(source.row_numbers, [2, 3])
        self.assertEqual(source.import_job_id, first.pk)
        self.assertEqual(source.technician_name, TECH)
        self.assertEqual(source.sheet, "Dados da operação")
        self.assertEqual(self.checksum(first), checksum)
        self.assertTrue(
            AuditEvent.objects.filter(
                action="supplier.import.create", object_id=supplier.pk
            ).exists()
        )
        self.assertTrue(
            Technician.objects.filter(
                name_key=name_key(TECH), origin_region=supplier.region
            ).exists()
        )
        second, _ = self.upload(
            [self.row("RAC1A23", technician="  CLARA SILVA ", kind="RAC")],
            "RAC",
            "TÉCNICO",
        )
        self.assertEqual(self.finish(second)["suppliers_created"], 0)
        self.assertEqual(Supplier.objects.count(), 1)
        self.assertEqual(SupplierImportSource.objects.count(), 1)
        self.assertEqual(Technician.objects.count(), 1)
        self.assertEqual(SupplierImportSource.objects.get().import_job_id, second.pk)

    def test_missing_technician_creates_a_pending_supplier_and_still_shows_source_metadata(
        self,
    ):
        job, _ = self.upload(
            [self.row(technician="")], technician_header="Outra coluna"
        )
        self.finish(job)
        row = reference_row(TAX)
        self.assertEqual(row.state, "missing")
        self.assertEqual(row.technician, "")
        self.assertFalse(Technician.objects.exists())
        self.assertFalse(SupplierTechnicianReference.objects.exists())
        response = self.client.get(
            reverse("operations:supplier_reference_review", args=[TAX])
        )
        self.assertContains(response, job.original_name)
        self.assertContains(response, "O arquivo não informou um técnico")

    def test_new_supplier_name_and_technician_are_inherited_by_all_operation_views_and_filters(
        self,
    ):
        job, _ = self.upload([self.row()])
        self.finish(job)
        supplier = Supplier.objects.get()
        monitoring = self.client.get(
            reverse("vehicles:list"), {"tecnico": TECH, "fornecedor": TAX}
        )
        self.assertEqual(monitoring.context["page"].paginator.count, 1)
        self.assertEqual(monitoring.context["page"][0].technician_name, TECH)
        self.assertIn(TECH, monitoring.context["technicians"])
        dashboard = self.client.get(
            reverse("dashboard"), {"tecnico": TECH, "tab": "prod"}
        )
        self.assertEqual(dashboard.context["total"], 1)
        self.assertEqual(dashboard.context["by_owner"][0]["name"], TECH)
        self.assertContains(
            self.client.get(reverse("suppliers:board")), supplier.display_name
        )
        self.assertContains(
            self.client.get(
                reverse("tracking:detail", args=[Episode.objects.get().pk])
            ),
            TECH,
        )
        detail = self.client.get(reverse("suppliers:detail", args=[supplier.pk]))
        self.assertEqual(detail.context["current_technician_name"], TECH)
        evolution = self.client.get(reverse("suppliers:evolution"), {"tecnico": TECH})
        self.assertEqual(evolution.context["weekly_page"][0]["technician"], TECH)
        csv = self.client.get(
            reverse("vehicles:export_csv"), {"tecnico": TECH}
        ).content.decode("utf-8-sig")
        self.assertIn("AUT1A23", csv)
        self.assertIn(TECH, csv)
        reference = reference_row(TAX)
        self.assertEqual(reference.state, "automatic")
        self.assertTrue(reference.reference.automatically_linked)
        self.assertIn("NDE3", reference.origin)
        self.assertEqual(reference.registrations[0].import_job.segment, "GF")

    def test_cnpj_with_or_without_mask_reuses_legacy_registration_and_keeps_filters_working(
        self,
    ):
        supplier = Supplier.objects.create(
            tax_id="01.234.567/0001-89",
            display_name="Nome preservado",
            legal_name="Nome preservado",
        )
        job, page = self.upload(
            [self.row(), self.row("AUT2B34", tax="01.234.567/0001-89")]
        )
        self.assertEqual(page.context["data"]["new_suppliers"], 0)
        self.assertEqual(self.finish(job)["suppliers_created"], 0)
        self.assertEqual(Supplier.objects.count(), 1)
        self.assertEqual(
            set(Episode.objects.values_list("supplier_id", flat=True)), {supplier.pk}
        )
        response = self.client.get(reverse("vehicles:list"), {"fornecedor": TAX})
        self.assertEqual(response.context["page"].paginator.count, 2)
        self.assertEqual(len(reference_row(TAX).member_ids), 1)
        supplier.refresh_from_db()
        self.assertEqual(supplier.tax_id, "01.234.567/0001-89")
        self.assertEqual(supplier.display_name, "Nome preservado")

    def test_invalid_or_oversized_cnpj_is_never_truncated_into_an_existing_supplier(
        self,
    ):
        Supplier.objects.create(
            tax_id=TAX, display_name="Existente", legal_name="Existente"
        )
        values = [
            "9" + TAX,
            "cnpj:" + TAX,
            "00000000000000",
            "não informado",
            True,
            123.5,
        ]
        rows = [self.row(f"INV{i}A23", tax=value) for i, value in enumerate(values)]
        job, preview = self.upload(rows)
        self.assertEqual(preview.context["data"]["invalid_supplier_tax"], len(values))
        self.assertEqual(self.finish(job)["invalid_supplier_tax"], len(values))
        self.assertEqual(Supplier.objects.count(), 1)
        self.assertFalse(Episode.objects.exclude(supplier=None).exists())
        self.assertFalse(SupplierImportSource.objects.exists())

    def test_numeric_cnpj_preserves_leading_zero_and_is_not_duplicated_by_text_upload(
        self,
    ):
        first, _ = self.upload([self.row(tax=int(TAX))])
        self.finish(first)
        second, _ = self.upload([self.row("AUT2B34", tax=TAX)])
        self.finish(second)
        self.assertEqual(Supplier.objects.get().tax_id, TAX)
        self.assertEqual(Supplier.objects.count(), 1)

    def test_repeated_confirmation_is_idempotent_and_does_not_reopen_the_file(self):
        job, _ = self.upload([self.row()])
        self.finish(job)
        before = (
            Supplier.objects.count(),
            SupplierImportSource.objects.count(),
            AuditEvent.objects.count(),
            Technician.objects.count(),
        )
        with patch(
            "imports_app.services._open",
            side_effect=AssertionError("Already confirmed source must not be reread"),
        ):
            result = confirm(job, None, self.admin)
        self.assertEqual(result, job.summary)
        self.assertEqual(
            (
                Supplier.objects.count(),
                SupplierImportSource.objects.count(),
                AuditEvent.objects.count(),
                Technician.objects.count(),
            ),
            before,
        )

    def test_beyond_first_hundred_preview_rows_still_registers_new_cnpj(self):
        rows = [self.row(f"LOT{i:04d}") for i in range(100)] + [
            self.row("OUT1A23", tax=OTHER, name="Fornecedor fora da prévia")
        ]
        job, page = self.upload(rows)
        self.assertEqual(len(page.context["data"]["rows"]), 100)
        self.assertEqual(page.context["data"]["new_suppliers"], 2)
        self.assertEqual(self.finish(job)["suppliers_created"], 2)
        self.assertTrue(Supplier.objects.filter(tax_id=OTHER).exists())

    def test_conflicting_technicians_do_not_choose_the_first_name_and_can_be_reviewed(
        self,
    ):
        job, _ = self.upload(
            [
                self.row(technician="Técnica A"),
                self.row("AUT2B34", technician="Técnico B"),
            ]
        )
        self.finish(job)
        self.assertEqual(reference_row(TAX).state, "conflict")
        self.assertEqual(SupplierImportSource.objects.get().technician_name, "")
        self.assertEqual(
            {e.technician_name for e in with_technician_names(Episode.objects.all())},
            {"Sem responsável"},
        )
        selected = Technician.objects.get(name="Técnico B")
        response = self.client.post(
            reverse("operations:supplier_reference_review", args=[TAX]),
            {
                "origin_region": selected.origin_region_id,
                "technician": selected.pk,
                "reason": "Conferido com a oficina sintética.",
                "revision": reference_row(TAX).revision,
                "directory_revision": directory_revision(),
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            {e.technician_name for e in with_technician_names(Episode.objects.all())},
            {selected.name},
        )

    def test_registered_identity_confirmed_technician_and_portfolio_are_preserved(self):
        region = Region.objects.create(code="NDE4", name="NDE4 de teste")
        supplier = Supplier.objects.create(
            tax_id=TAX,
            display_name="Nome manual",
            legal_name="Razão manual",
            region=region,
            city="Cidade manual",
            state="SP",
            owner=self.operator,
            owner_manual=True,
            owner_source_name="Origem original",
            last_network_sync=timezone.now(),
        )
        technician = save_technician(
            actor=self.admin, name="Técnica confirmada", origin_region=region
        )
        SupplierTechnicianReference.objects.create(
            tax_id=TAX,
            technician=technician,
            technician_name=technician.name,
            reason="Decisão preservada.",
            source_fingerprint=reference_row(TAX).fingerprint,
            reviewed_by=self.admin,
        )
        before = list(Supplier.objects.values())
        users = User.objects.count()
        job, _ = self.upload(
            [
                self.row(
                    technician="Outro nome do arquivo", name="Outro nome empresarial"
                )
            ]
        )
        self.finish(job)
        # Branch recency is an existing daily-import feature, independent of technician confirmation.
        supplier.refresh_from_db()
        for key in (
            "display_name",
            "legal_name",
            "city",
            "state",
            "region_id",
            "owner_id",
            "owner_manual",
            "owner_source_name",
            "last_network_sync",
        ):
            self.assertEqual(getattr(supplier, key), before[0][key])
        self.assertEqual(User.objects.count(), users)
        self.assertEqual(reference_row(TAX).technician, technician.name)
        self.assertEqual(
            with_technician_names(Episode.objects.all()).get().technician_name,
            technician.name,
        )
        self.assertEqual(
            SupplierTechnicianReference.objects.get().reason, "Decisão preservada."
        )

    def test_only_missing_identity_fields_are_completed_in_existing_record(self):
        supplier = Supplier.objects.create(
            tax_id=TAX, display_name=TAX, legal_name="Nome legal preservado"
        )
        job, _ = self.upload([self.row()])
        summary = self.finish(job)
        supplier.refresh_from_db()
        self.assertEqual(summary["suppliers_created"], 0)
        self.assertEqual(summary["suppliers_completed"], 1)
        self.assertEqual(supplier.legal_name, "Nome legal preservado")
        self.assertEqual(supplier.display_name, "Oficina da planilha")
        self.assertEqual(
            (supplier.city, supplier.state, supplier.region.code),
            ("Fortaleza", "CE", "NDE3"),
        )

    def test_archived_supplier_is_not_duplicated_or_silently_reactivated(self):
        archived = Supplier.all_objects.create(
            tax_id=TAX,
            display_name="Arquivado",
            legal_name="Arquivado",
            is_deleted=True,
        )
        job, page = self.upload([self.row(), self.row("VAL1A23", tax=OTHER)])
        self.assertEqual(page.context["data"]["new_suppliers"], 1)
        self.assertTrue(
            any("arquivado" in x["message"] for x in page.context["data"]["issues"])
        )
        summary = self.finish(job)
        self.assertEqual(summary["ignored"], 1)
        self.assertEqual(summary["suppliers_created"], 1)
        self.assertEqual(Supplier.all_objects.filter(tax_id=TAX).count(), 1)
        archived.refresh_from_db()
        self.assertTrue(archived.is_deleted)
        self.assertFalse(Vehicle.objects.filter(plate="AUT1A23").exists())
        self.assertEqual(Episode.objects.get().vehicle.plate, "VAL1A23")

    def test_failed_row_rolls_back_new_supplier_and_does_not_poison_following_rows(
        self,
    ):
        job, _ = self.upload([self.row("BAD1A23"), self.row("VAL1A23", tax=OTHER)])
        original = Episode.save

        def save(episode, *args, **kwargs):
            if episode.vehicle.plate == "BAD1A23":
                raise IntegrityError("Synthetic row failure")
            return original(episode, *args, **kwargs)

        with patch.object(Episode, "save", save):
            summary = self.finish(job)
        self.assertEqual(summary["ignored"], 1)
        self.assertEqual(Supplier.objects.get().tax_id, OTHER)
        self.assertFalse(Vehicle.objects.filter(plate="BAD1A23").exists())
        self.assertEqual(SupplierImportSource.objects.get().row_numbers, [3])
        self.assertEqual(Technician.objects.count(), 1)

    def test_source_failure_rolls_back_the_entire_confirmation_without_altering_original_file(
        self,
    ):
        job, _ = self.upload([self.row()])
        checksum = self.checksum(job)
        with patch(
            "imports_app.supplier_sync.AuditEvent.log",
            side_effect=IntegrityError("Synthetic audit failure"),
        ):
            response = self.client.post(
                reverse("imports_app:confirm", args=[job.pk]), follow=True
            )
        self.assertContains(response, "Nenhuma alteração foi aplicada")
        self.assertFalse(Supplier.objects.exists())
        self.assertFalse(SupplierImportSource.objects.exists())
        self.assertFalse(Vehicle.objects.exists())
        self.assertFalse(Episode.objects.exists())
        self.assertFalse(AuditEvent.objects.exists())
        job.refresh_from_db()
        self.assertEqual(job.state, ImportJob.State.PREVIEW)
        self.assertEqual(self.checksum(job), checksum)

    def test_missing_or_conflicting_regions_do_not_invent_technician_origin(self):
        job, _ = self.upload(
            [self.row(region="NDE3"), self.row("AUT2B34", region="NDE4")]
        )
        self.finish(job)
        self.assertIsNone(Supplier.objects.get().region_id)
        self.assertEqual(SupplierImportSource.objects.get().districts, ["NDE3", "NDE4"])
        self.assertEqual(
            set(Technician.objects.values_list("origin_region__code", flat=True)),
            {"NDE3", "NDE4"},
        )

    def test_excel_contains_filtered_source_file_and_cnpj_as_text_without_formulas(
        self,
    ):
        job, _ = self.upload(
            [self.row(name="=2+2", technician="=1+1")], name="=origem.xlsx"
        )
        self.finish(job)
        csv = self.client.get(reverse("vehicles:export_csv")).content.decode(
            "utf-8-sig"
        )
        self.assertIn("'=2+2", csv)
        self.assertIn("'=1+1", csv)
        response = self.client.get(
            reverse("operations:supplier_registry_export"), {"q": TAX}
        )
        workbook = load_workbook(BytesIO(response.content))
        source = workbook["Importação diária"]
        self.assertEqual(source["B2"].value, TAX)
        self.assertEqual(source["B2"].data_type, "s")
        self.assertEqual(source["D2"].value, "=origem.xlsx")
        self.assertTrue(
            all(
                cell.data_type != "f"
                for sheet in workbook
                for cells in sheet
                for cell in cells
            )
        )
        workbook.close()

    def test_automatic_name_does_not_create_login_access_or_grant_a_portfolio(self):
        self.operator.first_name, self.operator.last_name = "Clara", "Sílva"
        self.operator.save()
        job, _ = self.upload([self.row()])
        self.finish(job)
        self.assertFalse(visible_suppliers(self.operator).exists())
        self.assertFalse(visible_episodes(self.operator).exists())
        self.assertIsNone(Supplier.objects.get().owner_id)
        self.assertIsNone(Episode.objects.get().assigned_to_id)

    def test_older_source_cannot_override_a_newer_confirmed_metadata_record(self):
        job, _ = self.upload([self.row()])
        self.finish(job)
        source = SupplierImportSource.objects.get()
        older = ImportJob.objects.create(
            user=self.admin,
            original_name="anterior.xlsx",
            stored_file="fixture.xlsx",
            state=ImportJob.State.DONE,
            confirmed_at=job.confirmed_at - timedelta(days=1),
        )
        records = SupplierRecords()
        supplier = Supplier.objects.get()
        records.add(
            supplier=supplier,
            created=False,
            row_number=2,
            name="Não sobrescrever",
            region=supplier.region,
            city="",
            state="",
            branch="",
            raw_technician="Outra pessoa",
        )
        save_supplier_sources(older, "Dados", records, self.admin)
        source.refresh_from_db()
        self.assertEqual(source.import_job_id, job.pk)
        self.assertEqual(source.technician_name, TECH)

    def test_administrator_and_csrf_are_required_for_imports_and_registry(self):
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.admin)
        self.assertEqual(csrf.post(reverse("imports_app:upload"), {}).status_code, 403)
        self.client.force_login(self.operator)
        for url in (
            reverse("imports_app:upload"),
            reverse("operations:supplier_registry"),
        ):
            self.assertEqual(self.client.get(url).status_code, 302)
            self.assertEqual(self.client.post(url, {}).status_code, 302)
        self.assertFalse(SupplierImportSource.objects.exists())

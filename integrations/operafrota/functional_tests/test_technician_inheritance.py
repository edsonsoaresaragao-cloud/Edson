from datetime import date, datetime, time
from importlib import import_module
from io import BytesIO, StringIO
from types import SimpleNamespace

from django.apps import apps
from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from audits.models import AuditEvent
from dashboards.technician_panel import TechnicianPanel
from imports_app.models import ImportJob
from suppliers.models import SupplierImportSource, SupplierTechnicianReference
from suppliers.registry import reference_row
from suppliers.technician_directory import save_technician, technician_revision
from suppliers.technician_links import reconcile_technician_links
from tracking.models import DailySnapshot, DailySnapshotItem, Episode, Stage, Status
from vehicles.models import Region, Supplier, Vehicle
from vehicles.technicians import supplier_technician_name, with_technician_names
from . import test_operations as operations
from . import test_technician_panel as fixtures


class TechnicianLinkInheritanceTests(TestCase):
    def setUp(self):
        operations.OperationsTests.setUp(self)
        self.nde3 = Region.objects.create(code="NDE3", name="NDE3")
        self.nde4 = Region.objects.create(code="NDE4", name="NDE4")
        self.person = save_technician(
            actor=self.admin, name="José Técnico", origin_region=self.nde3
        )
        self.other = save_technician(
            actor=self.admin, name="Bia Técnica", origin_region=self.nde4
        )
        self.supplier = Supplier.objects.create(
            tax_id=fixtures.TAX,
            display_name="Oficina sintética",
            legal_name="Oficina sintética",
            owner_source_name="JOSE TECNICO",
            owner=self.operator,
            region=self.nde3,
        )

    def test_registered_name_and_nde_link_cnpj_once_without_changing_portfolio(self):
        Supplier.objects.create(
            tax_id="01.234.567/0001-89",
            display_name="Grafia legada",
            legal_name="Grafia legada",
            owner_source_name="José Técnico",
            region=self.nde3,
        )
        before = list(Supplier.all_objects.values())
        self.assertEqual(reconcile_technician_links(self.admin)["linked"], 1)
        reference = SupplierTechnicianReference.objects.get(tax_id=fixtures.TAX)
        self.assertTrue(reference.automatically_linked)
        self.assertEqual(reference.technician, self.person)
        self.assertEqual(list(Supplier.all_objects.values()), before)
        self.assertEqual(self.person.supplier_references.count(), 1)
        self.assertEqual(reference_row(fixtures.TAX).state, "automatic")
        events = AuditEvent.objects.count()
        reconcile_technician_links(self.admin)
        self.assertEqual(AuditEvent.objects.count(), events)

    def test_manual_reference_has_priority_over_recognized_source_names(self):
        reference = SupplierTechnicianReference.objects.create(
            tax_id=fixtures.TAX,
            technician=self.other,
            technician_name=self.other.name,
            reviewed_by=self.admin,
            reason="Decisão manual preservada.",
            source_fingerprint=reference_row(fixtures.TAX).fingerprint,
        )
        before = SupplierTechnicianReference.objects.values().get(pk=reference.pk)
        reconcile_technician_links()
        self.assertEqual(
            SupplierTechnicianReference.objects.values().get(pk=reference.pk), before
        )

    def test_legacy_manual_name_is_connected_to_directory_without_rewriting_its_review(
        self,
    ):
        reference = SupplierTechnicianReference.objects.create(
            tax_id=fixtures.TAX,
            technician_name="JOSE TECNICO",
            reviewed_by=self.admin,
            reason="Decisão antiga preservada.",
            source_fingerprint=reference_row(fixtures.TAX).fingerprint,
        )
        reviewed_at = reference.reviewed_at
        self.assertEqual(reconcile_technician_links()["repaired"], 1)
        reference.refresh_from_db()
        self.assertEqual(reference.technician, self.person)
        self.assertEqual(reference.reviewed_at, reviewed_at)
        self.assertFalse(reference.automatically_linked)
        self.assertEqual(reference.reason, "Decisão antiga preservada.")

    def test_directory_edits_are_inherited_by_monitoring_and_base_without_reassigning_access(
        self,
    ):
        reconcile_technician_links()
        stage = Stage.objects.create(name="Etapa da herança")
        status = Status.objects.create(name="Status da herança", stage=stage)
        episode = Episode.objects.create(
            vehicle=Vehicle.objects.create(plate="HER1A11", segment="GF"),
            service_order="SS-HERANÇA",
            region=self.nde3,
            supplier=self.supplier,
            stage=stage,
            status=status,
            assigned_to=self.operator,
            created_by=self.admin,
            entry_at=timezone.now(),
        )
        save_technician(
            actor=self.admin,
            name="José Técnico Atualizado",
            origin_region=self.nde4,
            technician_id=self.person.pk,
            revision=technician_revision(self.person),
        )
        self.assertEqual(
            supplier_technician_name(self.supplier), "José Técnico Atualizado"
        )
        self.assertEqual(
            with_technician_names(Episode.objects).get(pk=episode.pk).technician_name,
            "José Técnico Atualizado",
        )
        self.assertEqual(
            reference_row(fixtures.TAX).reference.technician.origin_region, self.nde4
        )
        self.supplier.refresh_from_db()
        episode.refresh_from_db()
        self.assertEqual(
            (self.supplier.owner_id, episode.assigned_to_id),
            (self.operator.pk, self.operator.pk),
        )

    def test_daily_source_uses_registered_identity_and_invalidated_source_is_removed(
        self,
    ):
        job = ImportJob.objects.create(
            user=self.admin,
            segment="GF",
            state="done",
            original_name="fonte-sintetica.xlsx",
            confirmed_at=timezone.now(),
        )
        SupplierImportSource.objects.create(
            supplier=self.supplier,
            import_job=job,
            observed_at=job.confirmed_at,
            technician_candidates=[
                {"name": self.other.name, "spelling": self.other.name, "nde": "NDE4"}
            ],
        )
        reconcile_technician_links(self.admin)
        self.assertEqual(
            SupplierTechnicianReference.objects.get(tax_id=fixtures.TAX).technician,
            self.other,
        )
        job.state = "invalidated"
        job.save(update_fields=["state"])
        reconcile_technician_links()
        self.assertEqual(
            SupplierTechnicianReference.objects.get(tax_id=fixtures.TAX).technician,
            self.person,
        )

    def test_conflicting_sources_and_placeholder_names_are_not_assigned_to_a_person(
        self,
    ):
        reconcile_technician_links()
        self.supplier.owner_source_name = "José Técnico / Bia Técnica"
        self.supplier.save()
        self.assertEqual(reconcile_technician_links()["unlinked"], 1)
        self.assertIsNone(
            SupplierTechnicianReference.objects.get(tax_id=fixtures.TAX).technician
        )
        self.assertEqual(reference_row(fixtures.TAX).state, "conflict")
        save_technician(
            actor=self.admin, name="Giancarlo Nunes", origin_region=self.nde3
        )
        self.supplier.owner_source_name = "Giancarlo Nunes"
        self.supplier.save()
        reconcile_technician_links()
        self.assertIsNone(
            SupplierTechnicianReference.objects.get(tax_id=fixtures.TAX).technician
        )

    def test_startup_recovers_existing_cnpj_links_and_review_page_supports_system_actor(
        self,
    ):
        call_command("operafrota_refresh_bases", stdout=StringIO())
        reference = SupplierTechnicianReference.objects.get(tax_id=fixtures.TAX)
        self.assertIsNone(reference.reviewed_by_id)
        self.assertEqual(reference.technician, self.person)
        page = self.client.get(
            reverse("operations:supplier_reference_review", args=[fixtures.TAX])
        )
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Sistema · vínculo automático")
        exported = self.client.get(reverse("operations:supplier_registry_export"))
        workbook = load_workbook(BytesIO(exported.content))
        self.assertEqual(
            workbook["Base única"].cell(2, 10).value, "Sistema · vínculo automático"
        )
        self.assertEqual(workbook["Base única"].cell(2, 12).value, "NDE3")
        workbook.close()

    def test_reverse_cleanup_removes_only_generated_references(self):
        reconcile_technician_links()
        manual = SupplierTechnicianReference.objects.create(
            tax_id=fixtures.OTHER,
            technician=self.other,
            technician_name=self.other.name,
            reviewed_by=self.admin,
            reason="Referência manual mantida.",
        )
        migration = import_module("suppliers.migrations.0010_technician_inheritance")
        migration.remove_generated_links(apps, SimpleNamespace(connection=connection))
        self.assertTrue(
            SupplierTechnicianReference.objects.filter(pk=manual.pk).exists()
        )
        self.assertFalse(
            SupplierTechnicianReference.objects.filter(tax_id=fixtures.TAX).exists()
        )


class TechnicianProductionSourcesTests(TestCase):
    row = fixtures.TechnicianPanelTests.row
    upload = fixtures.TechnicianPanelTests.upload
    confirm_import = fixtures.TechnicianPanelTests.confirm_import
    technician = fixtures.TechnicianPanelTests.technician
    link = fixtures.TechnicianPanelTests.link
    make_supplier = fixtures.TechnicianPanelTests.make_supplier
    episode = fixtures.TechnicianPanelTests.episode
    conclude = fixtures.TechnicianPanelTests.conclude
    done = fixtures.TechnicianPanelTests.done
    goal = fixtures.TechnicianPanelTests.goal
    panel = fixtures.TechnicianPanelTests.panel
    realized = fixtures.TechnicianPanelTests.realized

    def setUp(self):
        fixtures.TechnicianPanelTests.setUp(self)

    def daily(self, day, rows=(), segment="GF", state="done", stock=None):
        moment = timezone.make_aware(datetime.combine(day, time(8)))
        ImportJob.objects.create(
            user=self.admin,
            segment="RAC" if segment == "RAC" else "GF",
            state=state,
            original_name="base-sintetica.xlsx",
            confirmed_at=moment,
        )
        base = DailySnapshot.objects.create(
            snapshot_date=day,
            segment=segment,
            attribution_captured=True,
            stock=len(rows) if stock is None else stock,
        )
        DailySnapshotItem.objects.bulk_create(
            [
                DailySnapshotItem(
                    snapshot=base,
                    plate=plate,
                    service_order=order,
                    supplier=supplier,
                    region=supplier.region if supplier else self.nde3,
                )
                for plate, order, supplier in rows
            ]
        )
        return base

    def test_imported_exits_count_plate_ss_pairs_and_weekly_goal(self):
        self.daily(
            date(2026, 12, 14),
            [
                ("AAA1A11", "SS-1", self.supplier),
                ("AAA1A12", "SS-1", self.supplier),
                ("AAA1A11", "SS-2", self.supplier),
            ],
        )
        self.daily(date(2026, 12, 15))
        self.goal(self.ana, 3)
        row = self.panel().technician_row(self.ana.pk)
        self.assertEqual((row["realized"], row["goal"], row["percent"]), (3, 3, 100))
        self.assertTrue(row["reached"])
        self.assertEqual(
            {item["source"] for item in row["conclusions"]}, {"Saída na importação"}
        )

    def test_manual_and_imported_completion_of_the_same_pair_count_once(self):
        self.daily(date(2026, 12, 14), [("AAA1A11", "SS-1", self.supplier)])
        self.daily(date(2026, 12, 15))
        self.done("AAA1A11", "SS-1", moment="2026-12-14T10:00:00-03:00")
        row = self.panel().technician_row(self.ana.pk)
        self.assertEqual(row["realized"], 1)
        self.assertEqual(row["conclusions"][0]["source"], "Entrega confirmada")

    def test_sunday_exit_detected_monday_counts_in_the_previous_week_without_recredit(
        self,
    ):
        self.daily(date(2026, 12, 20), [("AAA1A11", "SS-1", self.supplier)])
        self.daily(date(2026, 12, 21))
        self.done("AAA1A11", "SS-1", moment="2026-12-21T10:00:00-03:00")
        self.assertEqual(self.realized(), 1)
        self.assertEqual(self.realized(monday=fixtures.CURRENT), 0)

    def test_missing_incomplete_and_invalidated_bases_do_not_create_a_completion(self):
        self.daily(date(2026, 12, 14), [("AAA1A11", "SS-1", self.supplier)])
        self.daily(date(2026, 12, 15), state="invalidated")
        self.assertEqual(self.realized(), 0)
        DailySnapshot.objects.filter(snapshot_date=date(2026, 12, 15)).delete()
        self.daily(date(2026, 12, 16))
        self.assertEqual(self.realized(), 0)
        self.daily(date(2026, 12, 15), stock=2)
        self.assertEqual(self.realized(), 0)

    def test_transfer_between_suppliers_and_segments_is_not_a_completed_service(self):
        self.daily(date(2026, 12, 14), [("AAA1A11", "SS-1", self.supplier)])
        self.daily(date(2026, 12, 15))
        self.daily(date(2026, 12, 15), [("AAA1A11", "SS-1", self.other)], segment="RAC")
        self.daily(date(2026, 12, 16), segment="RAC")
        self.assertEqual(self.realized(), 0)
        self.assertEqual(self.realized(self.bia), 1)

    def test_returns_wait_for_a_new_exit_and_deleted_pairs_are_excluded(self):
        self.daily(date(2026, 12, 14), [("AAA1A11", "SS-1", self.supplier)])
        self.daily(date(2026, 12, 15))
        self.daily(date(2026, 12, 16), [("AAA1A11", "SS-1", self.supplier)])
        self.assertEqual(self.realized(), 0)
        episode = self.episode("BBB1A11", "SS-DELETED")
        episode.is_deleted = True
        episode.save()
        self.daily(date(2026, 12, 17), [("BBB1A11", "SS-DELETED", self.supplier)])
        self.daily(date(2026, 12, 18))
        row = self.panel().technician_row(self.ana.pk)
        self.assertEqual(row["realized"], 1)
        self.assertEqual({item["plate"] for item in row["conclusions"]}, {"AAA1A11"})

    def test_confirmed_excel_imports_produce_baixas_without_manual_delivery(self):
        self.clock.return_value = datetime.fromisoformat("2026-12-14T08:00:00-03:00")
        self.client.force_login(self.admin)
        self.confirm_import(self.upload([self.row("IMP1A11", "SS-IMPORTADA")]))
        self.link("1" * 14, self.ana)
        self.clock.return_value = datetime.fromisoformat("2026-12-15T08:00:00-03:00")
        self.client.force_login(self.admin)
        self.confirm_import(self.upload([self.row("IMP1A12", "SS-PERMANECE")]))
        self.clock.return_value = fixtures.NOW
        row = self.panel().technician_row(self.ana.pk)
        self.assertEqual(row["realized"], 1)
        self.assertEqual(row["conclusions"][0]["plate"], "IMP1A11")
        self.assertEqual(row["conclusions"][0]["concluded_on"], date(2026, 12, 14))
        self.assertEqual(row["conclusions"][0]["source"], "Saída na importação")

    def test_confirmation_preserves_supplier_and_restricted_report_hides_other_portfolio(
        self,
    ):
        self.supplier.owner = self.operator
        self.supplier.save()
        own = self.done("AAA1A11", "SS-OWN")
        private = self.done("AAA1A12", "SS-PRIVATE", self.other)
        Episode.objects.filter(pk=own.pk).update(supplier=self.other)
        Episode.objects.filter(pk=private.pk).update(supplier=self.supplier)
        row = self.panel(user=self.operator).technician_row(self.ana.pk)
        self.assertEqual(row["realized"], 1)
        self.assertEqual(row["conclusions"][0]["supplier"], self.supplier.display_name)
        self.assertIsNone(row["conclusions"][0]["episode_id"])
        self.assertIsNone(self.panel(user=self.operator).technician_row(self.bia.pk))

    def test_registered_technician_selector_is_nde_scoped_and_unknown_counts_follow_filters(
        self,
    ):
        self.loose.region = self.nde4
        self.loose.save()
        self.done("AAA1A11", "SS-1")
        self.done("AAA1A12", "SS-2", self.loose)
        page = self.client.get(
            self.url, {"semana": fixtures.WEEK, "nde": "NDE3", "tecnico": self.ana.pk}
        )
        self.assertEqual(
            [r["technician"].pk for r in page.context["rows"]], [self.ana.pk]
        )
        self.assertEqual(page.context["unlinked"]["realized"], 0)
        self.assertNotContains(page, "data-unlinked")
        mismatch = self.client.get(self.url, {"nde": "NDE3", "tecnico": self.bia.pk})
        self.assertIn("tecnico", mismatch.context["form"].errors)
        unlinked = self.client.get(self.url, {"semana": fixtures.WEEK, "nde": "NDE4"})
        self.assertEqual(unlinked.context["unlinked"]["realized"], 1)
        detail = self.client.get(
            reverse("technician_panel_unlinked"),
            {"semana": fixtures.WEEK, "nde": "NDE3"},
        )
        self.assertEqual(detail.context["row"]["realized"], 0)

    def test_nde_with_only_unlinked_production_keeps_its_visible_total(self):
        self.loose.region = Region.objects.create(code="NDE5", name="NDE5 sintético")
        self.loose.save()
        self.done("AAA1A11", "SS-SEM-TECNICO", self.loose)
        page = self.client.get(self.url, {"semana": fixtures.WEEK, "nde": "NDE5"})
        self.assertEqual(page.context["rows"], [])
        self.assertEqual(page.context["totals"]["realized"], 1)
        self.assertContains(page, "data-totals")

    def test_technician_filter_does_not_offer_names_from_other_access_portfolios(self):
        self.supplier.owner = self.operator
        self.supplier.save()
        self.client.force_login(self.operator)
        page = self.client.get(self.url)
        self.assertEqual(
            {item["value"] for item in page.context["technician_options"]},
            {str(self.ana.pk)},
        )
        self.assertNotContains(page, self.bia.name)

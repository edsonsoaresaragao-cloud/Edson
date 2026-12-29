from io import BytesIO
from unittest.mock import patch

from django.contrib.auth.models import Group, Permission, User
from django.db import IntegrityError, connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from accounts.access import visible_episodes, visible_suppliers
from audits.models import AuditEvent
from corporate_access.models import CorporateIdentity
from suppliers.models import (
    NPSImportBatch,
    SupplierNPSCatalog,
    SupplierTechnicianReference,
    Technician,
)
from suppliers.registry import registry_rows, reference_row
from suppliers.technician_directory import directory_revision, name_key, MISSING_NAMES
from tracking.models import Episode, Stage, Status
from vehicles.models import Region, Supplier, Vehicle
from . import test_operations as fixtures

TAX = "01234567000189"
OTHER = "23456789000188"


class SupplierRegistryTests(TestCase):
    def setUp(self):
        fixtures.OperationsTests.setUp(self)
        self.region = Region.objects.create(code="NDE3", name="Região sintética")
        self.batch = NPSImportBatch.objects.create(source_name="nps-sintetico.xlsx")
        self.list_url = reverse("operations:supplier_registry")
        self.export_url = reverse("operations:supplier_registry_export")

    def supplier(
        self,
        tax=TAX,
        name="Oficina sintética",
        technician="João da Silva",
        owner=None,
        manual=False,
        archived=False,
    ):
        return Supplier.all_objects.create(
            tax_id=tax,
            display_name=name,
            legal_name=name,
            owner_source_name=technician,
            owner=owner,
            owner_manual=manual,
            region=self.region,
            last_network_sync=timezone.now(),
            is_deleted=archived,
        )

    def catalog(self, supplier, name, batch=None, filename="nps-sintetico.xlsx"):
        return SupplierNPSCatalog.objects.create(
            supplier=supplier,
            display_name=supplier.display_name,
            owner_name=name,
            source_name=filename,
            imported_at=timezone.now(),
            import_batch=batch,
        )

    def review_url(self, tax=TAX):
        return reverse("operations:supplier_reference_review", args=[tax])

    def post_review(
        self,
        tax=TAX,
        name="João da Silva",
        reason="Confirmado com a oficina.",
        revision=None,
        client=None,
    ):
        technician = None
        if name_key(name) not in MISSING_NAMES and len(name) >= 2:
            technician, _ = Technician.objects.get_or_create(
                name_key=name_key(name),
                origin_region=self.region,
                defaults={"name": name},
            )
        return (client or self.client).post(
            self.review_url(tax),
            {
                "technician": technician.pk if technician else "",
                "origin_region": self.region.pk,
                "directory_revision": directory_revision(),
                "reason": reason,
                "revision": (
                    reference_row(tax).revision if revision is None else revision
                ),
            },
        )

    def snapshot(self):
        return {
            "suppliers": list(Supplier.all_objects.order_by("pk").values()),
            "catalogs": list(SupplierNPSCatalog.objects.order_by("pk").values()),
            "episodes": list(Episode.all_objects.order_by("pk").values()),
            "users": list(
                User.objects.order_by("pk").values(
                    "pk",
                    "username",
                    "first_name",
                    "last_name",
                    "is_active",
                    "is_superuser",
                    "is_staff",
                )
            ),
            "groups": list(User.groups.through.objects.order_by("pk").values()),
            "permissions": list(
                User.user_permissions.through.objects.order_by("pk").values()
            ),
        }

    def test_admin_card_and_readonly_consultation_keep_originals_intact(self):
        self.supplier()
        before = self.snapshot()
        self.assertContains(
            self.client.get(reverse("operations:admin_center")), self.list_url
        )
        for url in (self.list_url, self.review_url(), self.export_url):
            self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(SupplierTechnicianReference.objects.exists())
        self.assertFalse(AuditEvent.objects.exists())

    def test_case_accents_and_whitespace_are_one_candidate_without_changing_sources(
        self,
    ):
        supplier = self.supplier(technician="  JÓÃO   DA SILVA ")
        catalog = self.catalog(supplier, "João da Silva", self.batch)
        before = self.snapshot()
        row = reference_row(TAX)
        self.assertEqual(row.state, "unique")
        self.assertEqual(len(row.candidates), 1)
        self.assertEqual(row.technician, "JÓÃO DA SILVA")
        self.assertGreater(row.aliases, 0)
        self.assertEqual(len(row.sources), 2)
        self.assertEqual(self.snapshot(), before)
        supplier.refresh_from_db()
        catalog.refresh_from_db()
        self.assertEqual(supplier.owner_source_name, "  JÓÃO   DA SILVA ")
        self.assertEqual(catalog.owner_name, "João da Silva")

    def test_masked_legacy_cnpj_and_plain_cnpj_form_one_row(self):
        a = self.supplier(technician="Ana Souza")
        b = self.supplier(
            tax="01.234.567/0001-89",
            name="Nome legado",
            technician="ANA SOUZA",
            archived=True,
        )
        rows = registry_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].tax_id, TAX)
        self.assertEqual(set(rows[0].member_ids), {a.pk, b.pk})
        self.assertEqual(rows[0].state, "unique")
        self.assertFalse(rows[0].archived)
        self.assertEqual(Supplier.all_objects.count(), 2)

    def test_different_technicians_are_pending_instead_of_choosing_automatically(self):
        supplier = self.supplier(technician="Bruno Melo")
        self.catalog(supplier, "Francisco Bezerra", self.batch)
        row = reference_row(TAX)
        self.assertEqual(row.state, "conflict")
        self.assertEqual(row.technician, "")
        self.assertEqual(
            {c["name"] for c in row.candidates}, {"Bruno Melo", "Francisco Bezerra"}
        )
        response = self.client.get(self.review_url())
        self.assertContains(response, "Pendente de revisão")
        self.assertContains(response, "Último arquivo NPS")

    def test_old_and_legacy_nps_are_informative_not_authoritative(self):
        supplier = self.supplier()
        self.catalog(supplier, "Outro nome antigo", self.batch)
        NPSImportBatch.objects.create(source_name="novo-arquivo.xlsx")
        row = reference_row(TAX)
        self.assertEqual(row.state, "unique")
        self.assertEqual(row.technician, "João da Silva")
        self.assertFalse(
            next(s for s in row.sources if s["kind"] == "nps")["considered"]
        )
        SupplierNPSCatalog.objects.update(import_batch=None)
        self.assertEqual(reference_row(TAX).state, "unique")

    def test_manual_owner_wins_without_reassigning_any_portfolio(self):
        supplier = self.supplier(
            owner=self.operator, manual=True, technician="Nome da rede"
        )
        self.catalog(supplier, "Nome NPS", self.batch)
        before = self.snapshot()
        row = reference_row(TAX)
        self.assertEqual(row.state, "linked")
        self.assertEqual(row.technician, self.operator.get_full_name())
        self.assertEqual(len(row.candidates), 3)
        self.assertEqual(self.snapshot(), before)

    def test_distinct_linked_users_with_same_name_are_not_merged(self):
        self.operator.first_name, self.operator.last_name = "João", "Silva"
        self.operator.save()
        other = User.objects.create_user(
            "outro-tecnico", first_name="João", last_name="Silva"
        )
        self.supplier(owner=self.operator)
        self.supplier(tax="01.234.567/0001-89", owner=other)
        row = reference_row(TAX)
        self.assertEqual(row.state, "conflict")
        self.assertEqual(row.technician, "")

    def test_inactive_owner_missing_name_default_name_and_archived_cadastros(self):
        self.operator.is_active = False
        self.operator.save()
        self.supplier(owner=self.operator)
        self.supplier(OTHER, technician="", archived=True)
        self.supplier("34567890000177", technician="Giancarlo Nunes")
        self.assertEqual(reference_row(TAX).state, "inactive")
        self.assertEqual(reference_row(OTHER).state, "missing")
        self.assertTrue(reference_row(OTHER).archived)
        self.assertEqual(reference_row("34567890000177").state, "default")
        self.operator.is_active = True
        self.operator.first_name, self.operator.last_name = "Giancarlo", "Nunes"
        self.operator.save()
        Supplier.objects.filter(tax_id="34567890000177").update(owner=self.operator)
        self.assertEqual(reference_row("34567890000177").state, "linked")

    def test_invalid_cnpj_never_merges_or_gets_a_correction(self):
        self.supplier("invalido")
        self.supplier("000.000.000/0000-00")
        self.assertEqual(len(registry_rows()), 2)
        self.assertTrue(all(row.state == "invalid" for row in registry_rows()))
        self.assertEqual(
            self.client.get(self.review_url("00000000000000")).status_code, 404
        )
        self.assertEqual(
            self.client.post(self.review_url("99999999999999"), {}).status_code, 404
        )
        self.assertFalse(SupplierTechnicianReference.objects.exists())

    def test_authenticated_profile_admin_can_review_in_separate_table_with_audit(self):
        actor = User.objects.create_user(
            "admin-por-perfil", email="registry.admin.fixture@localiza.com"
        )
        actor.groups.add(Group.objects.get_or_create(name="ADMINISTRADOR")[0])
        CorporateIdentity.objects.create(
            user=actor, email=actor.email, verified_at=timezone.now()
        )
        self.client.force_login(actor)
        supplier = self.supplier(owner=self.operator, manual=True)
        stage = Stage.objects.create(name="Etapa sintética da referência")
        status = Status.objects.create(
            name="Status sintético da referência", stage=stage
        )
        Episode.objects.create(
            vehicle=Vehicle.objects.create(plate="REF1A23", segment="GF"),
            supplier=supplier,
            region=self.region,
            stage=stage,
            status=status,
            service_order="SS-REFERENCIA",
            created_by=self.admin,
            assigned_to=self.operator,
            entry_at=timezone.now(),
        )
        before = self.snapshot()
        self.assertRedirects(
            self.post_review(
                name="Técnico confirmado", reason="Confirmado na nova escala da rede."
            ),
            self.review_url(),
        )
        row = reference_row(TAX)
        self.assertEqual(row.state, "reviewed")
        self.assertEqual(row.technician, "Técnico confirmado")
        self.assertEqual(self.snapshot(), before)
        review = SupplierTechnicianReference.objects.get()
        self.assertEqual(review.reviewed_by_id, actor.pk)
        event = AuditEvent.objects.get(action="supplier.reference.review")
        self.assertEqual(event.user_id, actor.pk)
        self.assertEqual(event.object_id, review.pk)
        self.assertTrue(event.after["original_records_preserved"])
        self.assertTrue(event.after["portfolios_unchanged"])

    def test_correction_does_not_grant_new_technician_a_portfolio(self):
        supplier = self.supplier(owner=self.operator)
        other = User.objects.create_user(
            "novo-tecnico", first_name="Novo", last_name="Técnico"
        )
        other.user_permissions.add(Permission.objects.get(codename="view_episode"))
        self.post_review(name=other.get_full_name())
        self.assertFalse(visible_suppliers(other).exists())
        self.assertFalse(visible_episodes(other).exists())
        supplier.refresh_from_db()
        self.assertEqual(supplier.owner_id, self.operator.pk)

    def test_changed_sources_require_a_new_review_and_reject_stale_form(self):
        supplier = self.supplier()
        self.post_review()
        old_revision = reference_row(TAX).revision
        Supplier.objects.filter(pk=supplier.pk).update(owner_source_name="Maria Nova")
        row = reference_row(TAX)
        self.assertEqual(row.state, "stale")
        self.assertEqual(row.reference.technician_name, "João da Silva")
        self.assertEqual(row.technician, "João da Silva")
        response = self.post_review(name="Não sobrescrever", revision=old_revision)
        self.assertContains(response, "As fontes ou a revisão mudaram")
        self.assertEqual(AuditEvent.objects.count(), 1)
        self.assertEqual(
            SupplierTechnicianReference.objects.get().technician_name, "João da Silva"
        )
        self.assertRedirects(self.post_review(name="Maria Nova"), self.review_url())
        self.assertEqual(reference_row(TAX).state, "reviewed")
        self.assertEqual(SupplierTechnicianReference.objects.count(), 1)
        self.assertEqual(AuditEvent.objects.count(), 2)

    def test_concurrent_review_version_cannot_overwrite_newer_decision(self):
        self.supplier()
        version = reference_row(TAX).revision
        self.post_review(name="Decisão primeira", revision=version)
        response = self.post_review(name="Decisão atrasada", revision=version)
        self.assertContains(response, "Atualize as fontes")
        self.assertContains(response, "Atualizar fontes")
        self.assertEqual(
            SupplierTechnicianReference.objects.get().technician_name,
            "Decisão primeira",
        )
        self.assertEqual(AuditEvent.objects.count(), 1)

    def test_cosmetic_changes_do_not_invalidate_review(self):
        supplier = self.supplier()
        self.post_review()
        Supplier.objects.filter(pk=supplier.pk).update(
            owner_source_name="  JOAO   DA SILVA "
        )
        self.assertEqual(reference_row(TAX).state, "reviewed")

    def test_validation_csrf_and_failure_leave_sources_and_decisions_unchanged(self):
        self.supplier()
        before = self.snapshot()
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        self.assertEqual(self.post_review(client=client).status_code, 403)
        for name, reason in [
            ("", "Confirmado"),
            ("Sem responsável", "Confirmado"),
            ("Ana", "x"),
        ]:
            self.assertEqual(
                self.post_review(name=name, reason=reason).status_code, 200
            )
        self.assertFalse(SupplierTechnicianReference.objects.exists())
        with patch(
            "suppliers.registry.AuditEvent.log",
            side_effect=IntegrityError("synthetic failure"),
        ):
            response = self.post_review()
        self.assertContains(response, "Nenhuma correção foi aplicada")
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(SupplierTechnicianReference.objects.exists())
        self.assertFalse(AuditEvent.objects.exists())

    def test_non_admin_staff_full_permissions_and_unverified_accounts_are_blocked(self):
        self.supplier()
        self.operator.is_staff = True
        self.operator.save()
        self.operator.user_permissions.set(Permission.objects.all())
        self.operator.groups.add(Group.objects.get_or_create(name="GESTOR")[0])
        self.client.force_login(self.operator)
        for url in (self.list_url, self.export_url, self.review_url()):
            for method in (self.client.get, self.client.post):
                self.assertEqual(method(url).status_code, 302)
        self.client.force_login(self.admin)
        CorporateIdentity.objects.filter(user=self.admin).update(verified_at=None)
        self.assertIn("/acesso/entrar/", self.post_review().url)
        self.assertFalse(SupplierTechnicianReference.objects.exists())

    def test_filter_search_pagination_and_export_share_one_cnpj_list(self):
        Supplier.objects.bulk_create(
            [
                Supplier(
                    tax_id=str(10000000000000 + i),
                    display_name=f"Rede Sintética {i:04d}",
                    legal_name="Rede",
                    owner_source_name="João Silva",
                )
                for i in range(501)
            ]
        )
        response = self.client.get(
            self.list_url, {"q": "joao", "status": "unique", "page": 11}
        )
        self.assertEqual(response.context["page"].paginator.count, 501)
        self.assertEqual(len(response.context["page"]), 1)
        self.assertContains(response, "q=joao&amp;status=unique")
        exported = self.client.get(self.export_url, {"q": "joao", "status": "unique"})
        workbook = load_workbook(BytesIO(exported.content))
        self.assertEqual(workbook["Base única"].max_row, 502)
        self.assertEqual(
            len({workbook["Base única"].cell(row, 2).value for row in range(2, 503)}),
            501,
        )
        workbook.close()
        self.assertFalse(SupplierTechnicianReference.objects.exists())

    def test_export_cnpj_as_text_and_formula_like_names_as_literal_text(self):
        supplier = self.supplier(name="<Oficina & Companhia>")
        self.catalog(supplier, "João da Silva", self.batch, filename="=2+2.xlsx")
        self.post_review(name="=1+1", reason="Texto de teste sintético confirmado.")
        response = self.client.get(self.export_url, {"q": "01234567000189"})
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIn("private", response["Cache-Control"])
        workbook = load_workbook(BytesIO(response.content))
        self.assertEqual(workbook["Base única"]["B2"].value, TAX)
        self.assertEqual(workbook["Base única"]["B2"].data_type, "s")
        self.assertEqual(workbook["Base única"]["C2"].value, "=1+1")
        self.assertTrue(
            all(
                cell.data_type != "f"
                for sheet in workbook
                for cells in sheet
                for cell in cells
            )
        )
        workbook.close()
        self.assertContains(
            self.client.get(self.list_url), "&lt;Oficina &amp; Companhia&gt;"
        )

    def test_constant_query_count_and_no_password_fields_loaded_in_registry(self):
        supplier = self.supplier(owner=self.operator)
        self.catalog(supplier, "Outro técnico", self.batch)
        with CaptureQueriesContext(connection) as captured:
            rows = registry_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(captured), 3)
        self.assertFalse(any('"auth_user"."password"' in q["sql"] for q in captured))

    def test_empty_registry_and_export_are_valid_and_readonly(self):
        self.assertContains(
            self.client.get(self.list_url), "Nenhum fornecedor encontrado"
        )
        response = self.client.get(self.export_url)
        workbook = load_workbook(BytesIO(response.content))
        self.assertEqual(workbook["Base única"].max_row, 1)
        self.assertEqual(workbook["Fontes"].max_row, 1)
        workbook.close()
        self.assertEqual(self.client.post(self.export_url).status_code, 405)
        self.assertEqual(self.client.post(self.list_url).status_code, 405)

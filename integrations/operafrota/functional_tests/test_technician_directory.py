"""Synthetic directory, NDE selection and cross-application inheritance checks."""

import importlib
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

from django.apps import apps
from django.contrib.auth.models import Group, Permission, User
from django.db import IntegrityError, connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from accounts.access import visible_episodes, visible_suppliers
from accounts.models import UserProfile
from audits.models import AuditEvent
from corporate_access.models import CorporateIdentity
from suppliers.models import (
    NPSImportBatch,
    SupplierNPSCatalog,
    SupplierTechnicianReference,
    Technician,
    TechnicianAlias,
)
from suppliers.registry import reference_row
from suppliers.technician_directory import (
    directory_revision,
    name_key,
    save_technician,
    sync_technicians,
    technician_revision,
)
from tracking.models import Episode, Stage, Status
from vehicles.models import Region, Supplier, Vehicle
from vehicles.technicians import (
    supplier_technician_name,
    with_supplier_technicians,
    with_technician_names,
)
from . import test_operations as fixtures

TAX = "01234567000189"
OTHER = "23456789000188"


class TechnicianDirectoryTests(TestCase):
    def setUp(self):
        fixtures.OperationsTests.setUp(self)
        self.region = Region.objects.create(code="NDE3", name="NDE3 sintético")
        self.other_region = Region.objects.create(code="NDE4", name="NDE4 sintético")
        self.list_url = reverse("operations:technicians")
        self.create_url = reverse("operations:technician_create")
        self.supplier = Supplier.objects.create(
            tax_id=TAX,
            display_name="Oficina Alfa",
            legal_name="Oficina Alfa",
            region=self.region,
            owner=self.operator,
            owner_source_name="Nome importado antigo",
        )
        self.stage = Stage.objects.create(name="Etapa sintética da herança")
        self.status = Status.objects.create(
            name="Status sintético da herança", stage=self.stage
        )
        self.episode = Episode.objects.create(
            vehicle=Vehicle.objects.create(plate="HER1A23", segment="GF"),
            supplier=self.supplier,
            region=self.region,
            stage=self.stage,
            status=self.status,
            created_by=self.admin,
            entry_at=timezone.now(),
            assigned_to=self.operator,
            service_order="SS-HERANCA",
        )
        self.batch = NPSImportBatch.objects.create(source_name="heranca-nps.xlsx")
        self.catalog = SupplierNPSCatalog.objects.create(
            supplier=self.supplier,
            display_name="Oficina NPS Alfa",
            owner_name="Nome do NPS",
            district="NDE4",
            source_name=self.batch.source_name,
            imported_at=timezone.now(),
            import_batch=self.batch,
        )
        self.review_url = reverse("operations:supplier_reference_review", args=[TAX])

    def technician(self, name="Técnica Confirmada", region=None):
        return save_technician(
            actor=self.admin, name=name, origin_region=region or self.region
        )

    def confirm(self, selected, tax=TAX, **changes):
        return self.client.post(
            reverse("operations:supplier_reference_review", args=[tax]),
            {
                "technician": selected.pk,
                "origin_region": selected.origin_region_id,
                "reason": "Confirmado na escala sintética da oficina.",
                "revision": reference_row(tax).revision,
                "directory_revision": directory_revision(),
                **changes,
            },
        )

    def edit_url(self, technician):
        return reverse("operations:technician_edit", args=[technician.pk])

    def test_seed_names_by_source_nde_and_profile_without_confirming_or_changing_sources(
        self,
    ):
        UserProfile.objects.create(user=self.operator, region=self.other_region)
        self.supplier.owner_source_name = "  TÉCNICA ANA  / Técnica Bia;Técnica Cida"
        self.supplier.save()
        before = list(Supplier.objects.values())
        count = sync_technicians()
        self.assertGreater(count, 0)
        self.assertTrue(
            Technician.objects.filter(
                name="Técnica Bia", origin_region=self.region
            ).exists()
        )
        self.assertTrue(
            Technician.objects.filter(
                name="Nome do NPS", origin_region=self.other_region
            ).exists()
        )
        self.assertTrue(
            Technician.objects.filter(
                name=self.operator.get_full_name(), origin_region=self.other_region
            ).exists()
        )
        self.assertEqual(sync_technicians(), 0)
        self.assertEqual(list(Supplier.objects.values()), before)
        self.assertFalse(SupplierTechnicianReference.objects.exists())
        self.assertFalse(AuditEvent.objects.exists())

    def test_new_technician_returns_to_cnpj_with_selection_but_requires_confirmation(
        self,
    ):
        response = self.client.post(
            self.create_url + f"?cnpj={TAX}",
            {"name": "Técnica Nova", "origin_region": self.other_region.pk},
        )
        technician = Technician.objects.get(name="Técnica Nova")
        self.assertRedirects(response, self.review_url + f"?tecnico={technician.pk}")
        page = self.client.get(response.url)
        self.assertEqual(page.context["form"]["technician"].value(), technician.pk)
        self.assertEqual(
            page.context["form"]["origin_region"].value(), self.other_region.pk
        )
        self.assertFalse(SupplierTechnicianReference.objects.exists())
        self.assertEqual(AuditEvent.objects.get().action, "technician.create")
        self.assertRedirects(self.confirm(technician), self.review_url)

    def test_normalized_duplicate_is_blocked_in_same_nde_but_another_origin_is_distinct(
        self,
    ):
        self.technician("Ágata Silva")
        response = self.client.post(
            self.create_url,
            {"name": "  AGATA   SILVA ", "origin_region": self.region.pk},
        )
        self.assertContains(response, "já está cadastrado neste NDE")
        self.assertEqual(Technician.objects.count(), 1)
        self.technician("Ágata Silva", self.other_region)
        self.assertEqual(Technician.objects.count(), 2)
        for name, region in [
            ("Sem responsável", self.region.pk),
            ("Ana", "999999999"),
            ("A", self.region.pk),
        ]:
            self.assertEqual(
                self.client.post(
                    self.create_url, {"name": name, "origin_region": region}
                ).status_code,
                200,
            )
        self.assertEqual(Technician.objects.count(), 2)

    def test_reference_requires_registered_technician_matching_selected_nde(self):
        technician = self.technician()
        for changes in (
            {"origin_region": self.other_region.pk},
            {"technician": 999999},
            {"technician": "Nome livre"},
        ):
            self.assertEqual(self.confirm(technician, **changes).status_code, 200)
            self.assertFalse(SupplierTechnicianReference.objects.exists())
        page = self.client.get(self.review_url)
        options = page.context["technician_options"]
        self.assertIn(
            {
                "value": str(technician.pk),
                "text": technician.name,
                "nde": str(self.region.pk),
            },
            options,
        )
        self.assertContains(page, 'name="technician"')
        self.assertNotContains(page, 'name="technician_name"')

    def test_confirmed_name_is_inherited_in_monitoring_dashboard_detail_catalog_evolution_and_csv(
        self,
    ):
        technician = self.technician()
        self.assertRedirects(self.confirm(technician), self.review_url)
        monitor = self.client.get(
            reverse("vehicles:list"), {"tecnico": technician.name}
        )
        self.assertEqual([e.pk for e in monitor.context["page"]], [self.episode.pk])
        self.assertIn(technician.name, monitor.context["technicians"])
        self.assertNotIn(self.operator.get_full_name(), monitor.context["technicians"])
        dashboard = self.client.get(
            reverse("dashboard"), {"tecnico": technician.name, "tab": "prod"}
        )
        self.assertEqual(dashboard.context["total"], 1)
        self.assertEqual(dashboard.context["by_owner"][0]["name"], technician.name)
        self.assertContains(
            self.client.get(reverse("tracking:detail", args=[self.episode.pk])),
            technician.name,
        )
        detail = self.client.get(reverse("suppliers:detail", args=[self.supplier.pk]))
        self.assertEqual(detail.context["current_technician_name"], technician.name)
        listed = self.client.get(reverse("suppliers:list"), {"q": technician.name})
        self.assertEqual(listed.context["page"].paginator.count, 1)
        self.assertEqual(
            listed.context["page"][0].catalog_identity.owner_name, technician.name
        )
        evolution = self.client.get(
            reverse("suppliers:evolution"),
            {"tecnico": technician.name, "segmento": "GF"},
        )
        self.assertEqual(
            evolution.context["weekly_page"][0]["technician"], technician.name
        )
        csv = self.client.get(
            reverse("vehicles:export_csv"), {"tecnico": technician.name}
        ).content.decode("utf-8-sig")
        self.assertIn(technician.name, csv)
        self.assertIn(self.episode.vehicle.plate, csv)
        self.assertNotIn(
            self.episode.vehicle.plate,
            self.client.get(
                reverse("vehicles:export_csv"), {"tecnico": "Nome antigo"}
            ).content.decode(),
        )

    def test_edit_updates_all_linked_cnpjs_and_exports_without_rewriting_sources_or_login_scope(
        self,
    ):
        other = Supplier.objects.create(
            tax_id=OTHER,
            display_name="Oficina Beta",
            legal_name="Oficina Beta",
            region=self.region,
            owner=self.operator,
        )
        technician = self.technician()
        self.confirm(technician)
        self.confirm(technician, OTHER)
        sources = list(Supplier.objects.order_by("pk").values())
        catalog = list(SupplierNPSCatalog.objects.values())
        assignments = list(Episode.objects.values("id", "assigned_to_id", "region_id"))
        users = User.objects.count()
        response = self.client.post(
            self.edit_url(technician),
            {
                "name": "Técnica Renomeada",
                "origin_region": self.other_region.pk,
                "revision": technician_revision(technician),
            },
        )
        self.assertRedirects(response, self.list_url)
        self.assertEqual(
            supplier_technician_name(Supplier.objects.get(pk=other.pk)),
            "Técnica Renomeada",
        )
        self.assertEqual(
            with_technician_names(Episode.objects.all()).get().technician_name,
            "Técnica Renomeada",
        )
        self.assertEqual(list(Supplier.objects.order_by("pk").values()), sources)
        self.assertEqual(list(SupplierNPSCatalog.objects.values()), catalog)
        self.assertEqual(
            list(Episode.objects.values("id", "assigned_to_id", "region_id")),
            assignments,
        )
        self.assertEqual(User.objects.count(), users)
        row = reference_row(TAX)
        self.assertEqual(row.technician, "Técnica Renomeada")
        self.assertEqual(row.reference.technician_name, "Técnica Confirmada")
        workbook = load_workbook(
            BytesIO(
                self.client.get(reverse("operations:supplier_registry_export")).content
            )
        )
        self.assertEqual(workbook["Base única"]["C2"].value, "Técnica Renomeada")
        self.assertEqual(workbook["Base única"]["L2"].value, "NDE4")
        workbook.close()
        self.assertTrue(
            AuditEvent.objects.filter(
                action="technician.update", after__name="Técnica Renomeada"
            ).exists()
        )

    def test_source_alias_prevents_recreating_old_name_after_directory_rename_and_nde_edit(
        self,
    ):
        sync_technicians()
        technician = Technician.objects.get(name="Nome importado antigo")
        save_technician(
            actor=self.admin,
            name="Nome corrigido",
            origin_region=self.other_region,
            technician_id=technician.pk,
            revision=technician_revision(technician),
        )
        count = Technician.objects.count()
        self.assertEqual(sync_technicians(), 0)
        self.assertEqual(Technician.objects.count(), count)
        self.assertFalse(
            Technician.objects.filter(name="Nome importado antigo").exists()
        )
        self.assertEqual(
            TechnicianAlias.objects.get(
                origin_region=self.region, name_key=name_key("Nome importado antigo")
            ).technician_id,
            technician.pk,
        )

    def test_source_changes_flag_review_and_keep_confirmed_inherited_name(self):
        technician = self.technician()
        self.confirm(technician)
        old_revision = reference_row(TAX).revision
        Supplier.objects.filter(pk=self.supplier.pk).update(
            owner_source_name="Nome de outra fonte"
        )
        row = reference_row(TAX)
        self.assertEqual(row.state, "stale")
        self.assertEqual(row.technician, technician.name)
        self.assertEqual(
            with_technician_names(Episode.objects.all()).get().technician_name,
            technician.name,
        )
        self.assertContains(
            self.confirm(technician, revision=old_revision), "Atualize as fontes"
        )
        self.assertEqual(
            AuditEvent.objects.filter(action="supplier.reference.review").count(), 1
        )

    def test_directory_changed_since_opening_confirmation_requires_refresh(self):
        technician = self.technician()
        page = self.client.get(self.review_url)
        version = page.context["form"]["directory_revision"].value()
        save_technician(
            actor=self.admin,
            name="Novo nome",
            origin_region=self.region,
            technician_id=technician.pk,
            revision=technician_revision(technician),
        )
        self.assertContains(
            self.confirm(technician, directory_revision=version),
            "cadastro de técnicos mudou",
        )
        self.assertFalse(SupplierTechnicianReference.objects.exists())

    def test_concurrent_edit_and_audit_failure_do_not_overwrite_or_partially_save(self):
        technician = self.technician()
        version = technician_revision(technician)
        save_technician(
            actor=self.admin,
            name="Primeira edição",
            origin_region=self.region,
            technician_id=technician.pk,
            revision=version,
        )
        self.assertContains(
            self.client.post(
                self.edit_url(technician),
                {
                    "name": "Edição atrasada",
                    "origin_region": self.region.pk,
                    "revision": version,
                },
            ),
            "Este técnico foi editado",
        )
        with patch(
            "suppliers.technician_directory.AuditEvent.log",
            side_effect=IntegrityError("synthetic failure"),
        ):
            self.assertContains(
                self.client.post(
                    self.create_url,
                    {"name": "Não gravar", "origin_region": self.region.pk},
                ),
                "Não foi possível salvar",
            )
        self.assertEqual(Technician.objects.get().name, "Primeira edição")
        self.assertFalse(
            TechnicianAlias.objects.filter(name_key=name_key("Não gravar")).exists()
        )

    def test_names_are_text_in_excel_and_csv_and_do_not_inject_html(self):
        technician = self.technician("=2+2")
        self.confirm(technician)
        csv = self.client.get(reverse("vehicles:export_csv")).content.decode(
            "utf-8-sig"
        )
        self.assertIn("'=2+2", csv)
        save_technician(
            actor=self.admin,
            name="<script>synthetic</script>",
            origin_region=self.region,
            technician_id=technician.pk,
            revision=technician_revision(technician),
        )
        page = self.client.get(self.list_url)
        self.assertContains(page, "&lt;script&gt;synthetic&lt;/script&gt;")
        self.assertNotContains(page, "<script>synthetic</script>")

    def test_profile_admin_authorization_csrf_and_readonly_gets(self):
        actor = User.objects.create_user(
            "directory-admin", email="directory.admin.fixture@localiza.com"
        )
        actor.groups.add(Group.objects.get_or_create(name="ADMINISTRADOR")[0])
        CorporateIdentity.objects.create(
            user=actor, email=actor.email, verified_at=timezone.now()
        )
        technician = self.technician()
        urls = (self.list_url, self.create_url, self.edit_url(technician))
        self.client.force_login(actor)
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(AuditEvent.objects.count(), 1)
        self.assertEqual(Technician.objects.count(), 1)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(actor)
        self.assertEqual(
            csrf.post(
                self.create_url, {"name": "Bloqueado", "origin_region": self.region.pk}
            ).status_code,
            403,
        )
        self.operator.user_permissions.set(Permission.objects.all())
        self.client.force_login(self.operator)
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 302)
            self.assertEqual(self.client.post(url, {}).status_code, 302)
        self.client.force_login(actor)
        CorporateIdentity.objects.filter(user=actor).update(verified_at=None)
        self.assertIn("/acesso/entrar/", self.client.get(self.list_url).url)

    def test_confirming_does_not_expand_user_portfolio_or_reassign_responsibility(self):
        outsider = User.objects.create_user(
            "outside-directory",
            email="outside.fixture@localiza.com",
            first_name="Técnica",
            last_name="Confirmada",
        )
        outsider.user_permissions.add(Permission.objects.get(codename="view_episode"))
        CorporateIdentity.objects.create(
            user=outsider, email=outsider.email, verified_at=timezone.now()
        )
        self.confirm(self.technician())
        self.assertFalse(visible_suppliers(outsider).exists())
        self.assertFalse(visible_episodes(outsider).exists())
        self.assertTrue(
            visible_suppliers(self.operator).filter(pk=self.supplier.pk).exists()
        )
        self.client.force_login(outsider)
        self.assertEqual(
            self.client.get(
                reverse("tracking:detail", args=[self.episode.pk])
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                reverse("suppliers:detail", args=[self.supplier.pk])
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(reverse("vehicles:list"), {"tecnico": "Técnica Confirmada"})
            .context["page"]
            .paginator.count,
            0,
        )

    def test_masked_cnpj_inherits_and_annotations_do_not_add_per_supplier_queries(self):
        technician = self.technician()
        self.confirm(technician)
        legacy = Supplier.objects.create(
            tax_id="01.234.567/0001-89",
            display_name="Legado",
            legal_name="Legado",
            region=self.region,
        )
        with CaptureQueriesContext(connection) as queries:
            names = [
                supplier_technician_name(s)
                for s in with_supplier_technicians(Supplier.objects.all())
            ]
        self.assertEqual(len(queries), 1)
        self.assertEqual(names, [technician.name, technician.name])
        self.assertEqual(supplier_technician_name(legacy), technician.name)

    def test_directory_seed_migration_links_unambiguous_old_reviews_and_preserves_ambiguous_origins(
        self,
    ):
        SupplierTechnicianReference.objects.create(
            tax_id=TAX,
            technician_name="Técnica anterior",
            reason="Decisão já confirmada.",
            source_fingerprint=reference_row(TAX).fingerprint,
            reviewed_by=self.admin,
        )
        Supplier.objects.create(
            tax_id=OTHER,
            display_name="Origem A",
            legal_name="Origem A",
            region=self.region,
            owner_source_name="Outro técnico",
        )
        Supplier.objects.create(
            tax_id="23.456.789/0001-88",
            display_name="Origem B",
            legal_name="Origem B",
            region=self.other_region,
        )
        SupplierTechnicianReference.objects.create(
            tax_id=OTHER,
            technician_name="Origem a validar",
            reason="Referência anterior.",
            source_fingerprint="",
            reviewed_by=self.admin,
        )
        before = list(Supplier.objects.order_by("pk").values())
        migration = importlib.import_module(
            "suppliers.migrations.0007_seed_technicians"
        )
        migration.seed_directory(apps, SimpleNamespace(connection=connection))
        reference = SupplierTechnicianReference.objects.get(tax_id=TAX)
        self.assertEqual(reference.technician.name, "Técnica anterior")
        self.assertEqual(reference.technician.origin_region_id, self.region.pk)
        self.assertIsNone(
            SupplierTechnicianReference.objects.get(tax_id=OTHER).technician_id
        )
        self.assertEqual(list(Supplier.objects.order_by("pk").values()), before)
        self.assertFalse(AuditEvent.objects.exists())

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from suppliers.models import SupplierNPSCatalog
from vehicles.technicians import with_technician_names
from . import test_technician_filters as fixtures


class SupplierCurrentTechnicianTests(TestCase):
    supplier = fixtures.TechnicianFilterTests.supplier
    episode = fixtures.TechnicianFilterTests.episode

    def setUp(self):
        fixtures.TechnicianFilterTests.setUp(self)

    def detail(self, supplier):
        response = self.client.get(reverse("suppliers:detail", args=[supplier.pk]))
        self.assertEqual(response.status_code, 200)
        return response

    def test_current_owner_takes_priority_over_old_network_nps_and_plate_assignee(self):
        self.a1.assigned_to = self.other
        self.a1.save()
        catalog = SupplierNPSCatalog.objects.create(
            supplier=self.supplier_a,
            display_name=self.supplier_a.display_name,
            owner_name="Técnico antigo da resposta NPS",
            source_name="nps-sintetico.xlsx",
            imported_at=timezone.now(),
        )
        response = self.detail(self.supplier_a)
        self.assertEqual(
            response.context["current_technician_name"], fixtures.TECHNICIAN
        )
        self.assertContains(response, "Técnico atual: " + fixtures.TECHNICIAN)
        self.assertNotContains(response, "Origem da rede:")
        self.assertNotContains(response, self.supplier_a.owner_source_name)
        self.supplier_a.refresh_from_db()
        catalog.refresh_from_db()
        self.assertEqual(self.supplier_a.owner_id, self.owner.pk)
        self.assertFalse(self.supplier_a.owner_manual)
        self.assertEqual(catalog.owner_name, "Técnico antigo da resposta NPS")

    def test_changing_owner_refreshes_the_name_without_replacing_imported_data(self):
        response = self.client.post(
            reverse("suppliers:owner_update", args=[self.supplier_a.pk]),
            {"owner": self.other.pk},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["current_technician_name"], fixtures.OTHER)
        self.assertContains(response, "Técnico atual: " + fixtures.OTHER)
        self.supplier_a.refresh_from_db()
        self.assertEqual(self.supplier_a.owner_id, self.other.pk)
        self.assertTrue(self.supplier_a.owner_manual)
        self.assertEqual(self.supplier_a.owner_source_name, "Nome antigo da planilha")
        monitoring = with_technician_names(type(self.a1).objects.filter(pk=self.a1.pk))
        self.assertEqual(monitoring.get().technician_name, fixtures.OTHER)

    def test_network_name_username_and_missing_name_match_monitoring(self):
        self.supplier_legacy.owner_source_name = "  " + fixtures.LEGACY + "  "
        self.supplier_legacy.save()
        missing = self.supplier("6", "Fornecedor sem técnico", source="   ")
        self.episode("SEM0001", missing)
        for supplier, expected in (
            (self.supplier_legacy, fixtures.LEGACY),
            (self.supplier_username, "Equipe #4"),
            (missing, "Sem responsável"),
        ):
            with self.subTest(supplier=supplier.pk):
                response = self.detail(supplier)
                self.assertEqual(response.context["current_technician_name"], expected)
                monitoring = with_technician_names(supplier.episode_set.all())
                self.assertEqual(monitoring.get().technician_name, expected)

    def test_supplier_without_plates_still_shows_its_current_technician(self):
        supplier = self.supplier("7", "Fornecedor sem placas", self.other)
        response = self.detail(supplier)
        self.assertEqual(response.context["current_technician_name"], fixtures.OTHER)
        self.assertContains(response, "Nenhuma placa atual neste fornecedor.")

    def test_current_technician_keeps_existing_portfolio_and_edit_permissions(self):
        self.client.force_login(self.owner)
        response = self.client.get(
            reverse("suppliers:detail", args=[self.supplier_b.pk])
        )
        self.assertEqual(response.status_code, 404)
        response = self.client.post(
            reverse("suppliers:owner_update", args=[self.supplier_a.pk]),
            {"owner": self.other.pk},
        )
        self.assertEqual(response.status_code, 403)
        self.supplier_a.refresh_from_db()
        self.assertEqual(self.supplier_a.owner_id, self.owner.pk)

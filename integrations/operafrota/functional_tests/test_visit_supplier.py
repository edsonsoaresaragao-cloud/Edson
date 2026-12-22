from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from suppliers.models import SupplierVisit
from . import test_portfolio as fixtures


class VisitSupplierTests(TestCase):
    episode = fixtures.PortfolioTests.episode

    def setUp(self):
        fixtures.PortfolioTests.setUp(self)
        self.url = reverse("suppliers:visit_create")

    def data(self, **changes):
        return {
            "supplier": str(self.mine.pk),
            "visited_at": timezone.localdate().isoformat(),
            "visit_type": "presencial",
            "notes": "Visita sintética de teste",
            **changes,
        }

    def test_label_search_metadata_and_choices_only_include_authorized_suppliers(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "suppliers/visit_form.html")
        self.assertEqual(
            response.context["form"].fields["supplier"].label, "Fornecedores"
        )
        self.assertContains(response, "Fornecedores:</label>")
        self.assertNotContains(response, "Supplier:</label>")
        self.assertContains(response, f'data-cnpj="{self.mine.tax_id}"')
        self.assertContains(response, "data-visit-supplier")
        self.assertContains(response, "Selecione um fornecedor")
        self.assertNotContains(response, self.foreign.tax_id)
        self.assertNotContains(response, self.foreign.display_name)

    def test_invalid_form_keeps_the_selected_supplier_and_the_search_control(self):
        response = self.client.post(self.url, self.data(visited_at=""))
        self.assertEqual(response.status_code, 200)
        self.assertIn("visited_at", response.context["form"].errors)
        self.assertEqual(
            response.context["form"]["supplier"].value(), str(self.mine.pk)
        )
        self.assertContains(response, f'value="{self.mine.pk}" selected')
        self.assertContains(response, "js/visit-supplier.js")
        self.assertFalse(SupplierVisit.objects.exists())

    def test_selected_supplier_saves_the_visit_with_author_and_existing_fields(self):
        response = self.client.post(
            self.url,
            self.data(
                visit_type="remota",
                nps_discussed="on",
                action="Retorno combinado",
                action_owner="Responsável de teste",
                action_due=timezone.localdate().isoformat(),
            ),
        )
        self.assertRedirects(
            response,
            reverse("suppliers:detail", args=[self.mine.pk]),
            fetch_redirect_response=False,
        )
        visit = SupplierVisit.objects.get()
        self.assertEqual(visit.supplier, self.mine)
        self.assertEqual(visit.visited_by, self.owner)
        self.assertEqual(visit.vehicle_count, 1)
        self.assertEqual(visit.visit_type, "remota")
        self.assertTrue(visit.nps_discussed)
        self.assertEqual(visit.notes, "Visita sintética de teste")
        self.assertEqual(visit.action, "Retorno combinado")
        self.assertEqual(visit.action_owner, "Responsável de teste")
        self.assertEqual(visit.action_due, timezone.localdate())

    def test_empty_or_forged_selection_is_rejected_on_the_server(self):
        for value in ("", str(self.foreign.pk), "999999999", "nome digitado"):
            with self.subTest(value=value):
                response = self.client.post(self.url, self.data(supplier=value))
                self.assertEqual(response.status_code, 200)
                self.assertIn("supplier", response.context["form"].errors)
                self.assertNotContains(response, self.foreign.tax_id)
                self.assertNotContains(response, self.foreign.display_name)
                self.assertFalse(SupplierVisit.objects.exists())

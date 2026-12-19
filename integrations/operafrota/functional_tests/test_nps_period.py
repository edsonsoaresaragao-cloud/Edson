from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from suppliers.models import NPSSnapshot, SupplierVisit
from tracking.models import Episode
from vehicles.models import Supplier, Vehicle
from . import test_technician_filters as fixtures


class NPSPeriodTests(TestCase):
    supplier = fixtures.TechnicianFilterTests.supplier
    episode = fixtures.TechnicianFilterTests.episode

    def setUp(self):
        fixtures.TechnicianFilterTests.setUp(self)
        self.today = timezone.localdate()
        self.year = self.today.year
        NPSSnapshot.objects.all().delete()
        SupplierVisit.objects.all().delete()
        self.snapshot(self.supplier_a, 1, 10, 80, promoters=9, detractors=1)
        self.snapshot(self.supplier_a, 2, 1, 100, promoters=1)
        self.snapshot(self.supplier_b, 1, 5, -100)
        self.snapshot(self.supplier_a2, 3, 2, -50, neutrals=1, detractors=1)
        self.snapshot(self.supplier_a, 1, 99999, -100, year=self.year - 1)
        self.snapshot(self.supplier_legacy, 1, 77777, 100, year=self.year - 1)
        self.snapshot(self.supplier_a, 1, 88888, -100, year=self.year + 1)

    def snapshot(self, supplier, month, responses, nps, year=None, **counts):
        return NPSSnapshot.objects.create(
            supplier=supplier,
            reference_period=date(year or self.year, month, 1),
            responses=responses,
            nps=nps,
            **counts,
        )

    def dashboard(self, **params):
        response = self.client.get("/", {"tab": "nps", **params})
        self.assertEqual(response.status_code, 200)
        return response

    def by_tax(self, response):
        return {row["supplier__tax_id"]: row for row in response.context["nps_rows"]}

    def test_default_year_merges_months_per_cnpj_and_excludes_other_years(self):
        response = self.dashboard()
        rows = self.by_tax(response)
        self.assertEqual(
            set(rows),
            {self.supplier_a.tax_id, self.supplier_b.tax_id, self.supplier_a2.tax_id},
        )
        self.assertEqual(rows[self.supplier_a.tax_id]["responses"], 11)
        self.assertEqual(rows[self.supplier_a.tax_id]["nps"], Decimal("81.82"))
        self.assertEqual(rows[self.supplier_a.tax_id]["cnpj"], "11.111.111/1111-11")
        for sentinel in ["99999", "77777", "88888"]:
            self.assertNotContains(response, sentinel)
        self.assertEqual(response.context["nps_period_label"], f"Ano {self.year}")
        form = response.context["nps_period_form"]
        self.assertEqual(
            list(form.fields["nps_ano"].choices), [(str(self.year), str(self.year))]
        )

    def test_month_combines_with_region_technician_supplier_and_segment(self):
        params = {
            "regiao": self.north.pk,
            "tecnico": fixtures.TECHNICIAN,
            "fornecedor": self.supplier_a.tax_id,
            "segmento": "GF",
        }
        response = self.dashboard(nps_ano=str(self.year), nps_mes="01", **params)
        rows = self.by_tax(response)
        self.assertEqual(set(rows), {self.supplier_a.tax_id})
        self.assertEqual(
            (
                rows[self.supplier_a.tax_id]["responses"],
                rows[self.supplier_a.tax_id]["nps"],
            ),
            (10, Decimal("80")),
        )
        self.assertEqual(response.context["nps_period_form"]["nps_mes"].value(), "1")
        february = self.by_tax(self.dashboard(nps_mes="2", **params))
        self.assertEqual(february[self.supplier_a.tax_id]["responses"], 1)
        self.assertEqual(february[self.supplier_a.tax_id]["nps"], Decimal("100"))
        self.assertEqual(
            self.by_tax(self.dashboard(nps_mes="1", **{**params, "segmento": "RAC"})),
            {},
        )
        self.assertEqual(
            self.by_tax(self.dashboard(nps_mes="3", regiao=self.south.pk)),
            {
                self.supplier_a2.tax_id: self.by_tax(self.dashboard(nps_mes="3"))[
                    self.supplier_a2.tax_id
                ]
            },
        )

    def test_exact_categories_override_rounded_or_stale_monthly_scores(self):
        NPSSnapshot.objects.filter(
            supplier=self.supplier_a, reference_period__year=self.year
        ).update(nps=-100)
        self.assertEqual(
            self.by_tax(self.dashboard())[self.supplier_a.tax_id]["nps"],
            Decimal("81.82"),
        )

    def test_legacy_monthly_scores_are_weighted_by_response_volume(self):
        self.snapshot(self.supplier_b, 2, 15, 100)
        row = self.by_tax(self.dashboard())[self.supplier_b.tax_id]
        self.assertEqual(row["responses"], 20)
        self.assertEqual(row["nps"], Decimal("50.00"))

    def test_duplicate_supplier_names_do_not_merge_different_cnpjs(self):
        self.supplier_b.display_name = self.supplier_a.display_name
        self.supplier_b.save()
        rows = self.by_tax(self.dashboard())
        self.assertEqual(rows[self.supplier_a.tax_id]["responses"], 11)
        self.assertEqual(rows[self.supplier_b.tax_id]["responses"], 5)
        self.assertEqual(len(rows), 3)

    def test_one_cnpj_in_multiple_districts_is_not_duplicated_and_inherits_the_scope(
        self,
    ):
        self.episode("ZZZ1A23", self.supplier_a, region=self.south)
        row = self.by_tax(self.dashboard())[self.supplier_a.tax_id]
        self.assertEqual(row["responses"], 11)
        self.assertEqual(row["supplier__region__code"], "NORTE-FIX, SUL-FIX")
        rows = self.by_tax(self.dashboard(regiao=self.south.pk))
        self.assertEqual(set(rows), {self.supplier_a.tax_id, self.supplier_a2.tax_id})
        self.assertEqual(rows[self.supplier_a.tax_id]["responses"], 11)
        self.assertEqual(
            rows[self.supplier_a.tax_id]["supplier__region__code"], "SUL-FIX"
        )
        self.assertEqual(
            rows[self.supplier_a2.tax_id]["supplier__region__code"], "SUL-FIX"
        )

    def test_invalid_month_or_non_current_year_never_broadens_the_period(self):
        for params in [
            {"nps_mes": "13"},
            {"nps_mes": "-1"},
            {"nps_mes": "9" * 100},
            {"nps_ano": str(self.year - 1)},
            {"nps_ano": str(self.year + 1)},
            {"nps_ano": "invalid"},
        ]:
            with self.subTest(params=params):
                response = self.dashboard(**params)
                self.assertEqual(response.context["nps_rows"], [])
                self.assertTrue(response.context["nps_period_form"].errors)
                self.assertEqual(response.context["total"], 6)
                self.assertEqual(response.context["nps_visited"], 0)

    def test_restricted_portfolio_and_current_suppliers_are_required(self):
        self.client.force_login(self.owner)
        rows = self.by_tax(self.dashboard())
        self.assertEqual(set(rows), {self.supplier_a.tax_id, self.supplier_a2.tax_id})
        self.assertEqual(self.by_tax(self.dashboard(tecnico=fixtures.OTHER)), {})
        self.assertEqual(
            self.by_tax(self.dashboard(fornecedor=self.supplier_b.tax_id)), {}
        )
        self.a2.bi_present = False
        self.a2.save()
        self.assertEqual(set(self.by_tax(self.dashboard())), {self.supplier_a.tax_id})

    def test_zero_or_missing_scores_are_not_invented_or_silently_dropped(self):
        self.snapshot(self.supplier_username, 1, 0, 100)
        rows = self.by_tax(self.dashboard())
        self.assertIsNone(rows[self.supplier_username.tax_id]["nps"])
        self.snapshot(self.supplier_a, 4, 2, None)
        row = self.by_tax(self.dashboard())[self.supplier_a.tax_id]
        self.assertEqual(row["responses"], 13)
        self.assertIsNone(row["nps"])

    def test_current_year_rotates_using_the_local_calendar(self):
        with patch(
            "dashboards.views.timezone.localdate",
            return_value=date(self.year + 1, 1, 1),
        ):
            response = self.dashboard()
        rows = self.by_tax(response)
        self.assertEqual(set(rows), {self.supplier_a.tax_id})
        self.assertEqual(rows[self.supplier_a.tax_id]["responses"], 88888)
        self.assertEqual(response.context["nps_current_year"], self.year + 1)

    def test_visit_cards_follow_month_year_and_portfolio_without_old_or_future_visits(
        self,
    ):
        dates = [
            date(self.year, 1, 1),
            date(self.year, 2, 1),
            date(self.year - 1, 12, 31),
            date(self.year + 1, 1, 1),
        ]
        for day in dates:
            SupplierVisit.objects.create(
                supplier=self.supplier_a, visited_at=day, visited_by=self.admin
            )
        # January is always in the current year; February is only visited when it has arrived.
        january = self.dashboard(nps_mes="1", tecnico=fixtures.TECHNICIAN)
        self.assertEqual(january.context["nps_visited"], 1)
        self.assertEqual(january.context["nps_pending_visits"], 1)
        self.assertEqual(january.context["nps_coverage"], 50)
        supplier = self.dashboard(nps_mes="1", fornecedor=self.supplier_a.tax_id)
        self.assertEqual(supplier.context["nps_pending_visits"], 0)
        self.assertEqual(supplier.context["nps_coverage"], 100)
        december = self.dashboard(nps_mes="12", fornecedor=self.supplier_a.tax_id)
        self.assertEqual(december.context["nps_visited"], 0)

    def test_period_fields_share_the_operational_form_and_do_not_change_plate_counts(
        self,
    ):
        response = self.dashboard(nps_mes="2", tecnico=fixtures.TECHNICIAN)
        self.assertContains(response, 'name="nps_ano"')
        self.assertContains(response, 'name="nps_mes"')
        self.assertContains(response, 'form="dashboard-filters"')
        self.assertEqual(response.context["active_tab"], "nps")
        self.assertEqual(response.context["total"], 2)
        self.assertEqual(len(response.context["by_owner"]), 1)
        self.assertEqual(response.context["by_owner"][0]["plates"], 2)
        self.assertEqual(self.by_tax(self.dashboard(nps_mes="12")), {})

    def test_consolidation_does_not_truncate_suppliers_at_500_rows(self):
        suppliers = Supplier.objects.bulk_create(
            [
                Supplier(
                    tax_id=str(10000 + index).zfill(14),
                    legal_name=f"Rede {index}",
                    display_name=f"Rede {index}",
                    region=self.north,
                    owner=self.owner,
                )
                for index in range(501)
            ]
        )
        vehicles = Vehicle.objects.bulk_create(
            [Vehicle(plate=f"NPS{index:04d}", segment="GF") for index in range(501)]
        )
        Episode.objects.bulk_create(
            [
                Episode(
                    vehicle=vehicle,
                    supplier=supplier,
                    service_order="NPS-SS",
                    region=self.north,
                    stage=self.stage,
                    status=self.status,
                    entry_at=timezone.now(),
                    created_by=self.admin,
                )
                for vehicle, supplier in zip(vehicles, suppliers)
            ]
        )
        NPSSnapshot.objects.bulk_create(
            [
                NPSSnapshot(
                    supplier=supplier,
                    reference_period=date(self.year, 1, 1),
                    responses=1,
                    nps=100,
                )
                for supplier in suppliers
            ]
        )
        rows = self.by_tax(self.dashboard())
        self.assertEqual(len(rows), 504)
        self.assertIn(suppliers[-1].tax_id, rows)

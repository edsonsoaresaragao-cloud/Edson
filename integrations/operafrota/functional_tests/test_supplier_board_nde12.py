from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from corporate_access.models import CorporateIdentity
from tracking.models import DailySnapshot, DailySnapshotItem, Episode
from vehicles.models import Region
from . import test_supplier_board_gf as fixtures
from .test_technician_filters import LinkCollector


class SupplierBoardNDE12Tests(TestCase):
    supplier = fixtures.SupplierBoardGFTests.supplier
    episode = fixtures.SupplierBoardGFTests.episode
    row = fixtures.SupplierBoardGFTests.row
    upload = fixtures.SupplierBoardGFTests.upload
    confirm = fixtures.SupplierBoardGFTests.confirm
    report = fixtures.SupplierBoardGFTests.report
    records = fixtures.SupplierBoardGFTests.records
    import_pair = fixtures.SupplierBoardGFTests.import_pair
    north_row = fixtures.SupplierBoardGFTests.north_row

    def setUp(self):
        fixtures.SupplierBoardGFTests.setUp(self)
        self.south.code = "NDE12"
        self.south.save()
        self.nde2 = Region.objects.create(code="NDE2", name="NDE2")
        self.nde4 = Region.objects.create(code="NDE4", name="NDE4")
        for supplier in (self.supplier_a, self.supplier_a2, self.supplier_b):
            supplier.region = self.south
            supplier.save()

    def mixed_rows(self):
        return fixtures.SupplierBoardGFTests.mixed_rows(self, region="NDE12") + [
            self.row("GFB0001", "GF-B1", supplier="2", region="NDE12"),
            self.row("GFB0002", "GF-B2", supplier="2", region="NDE12"),
            self.row("ASB0001", "AS-B", supplier="2", kind="MEOO", region="NDE12"),
            self.row("GFC0001", "GF-C", supplier="3", region="NDE12"),
            self.row("ASC0001", "AS-C", supplier="3", kind="MEOO", region="NDE12"),
        ]

    def rac_rows(self):
        return fixtures.SupplierBoardGFTests.rac_rows(self) + [
            self.row("RAB0001", "RAC-B1", supplier="2", kind="RAC", region="NDE2"),
            self.row("RAB0002", "RAC-B2", supplier="2", kind="RAC", region="NDE2"),
            self.row("RAC1001", "RAC-C1", supplier="3", kind="RAC", region="NDE4"),
            self.row("RAC1002", "RAC-C2", supplier="3", kind="RAC", region="NDE4"),
            self.row("RAC1003", "RAC-C3", supplier="3", kind="RAC", region="NDE4"),
        ]

    def test_nde12_gf_and_subscription_join_each_cnpj_in_its_rac_region(self):
        self.import_pair()
        before = list(DailySnapshotItem.objects.order_by("pk").values())
        for region, supplier, counts in (
            (self.north, self.supplier_a, {"GF": 4, "MEOO": 2, "RAC": 18}),
            (self.nde2, self.supplier_a2, {"GF": 2, "MEOO": 1, "RAC": 2}),
            (self.nde4, self.supplier_b, {"GF": 1, "MEOO": 1, "RAC": 3}),
        ):
            with self.subTest(region=region.code):
                response = self.report(regiao=str(region.pk))
                record = self.records(response)[str(region.pk), supplier.pk]
                self.assertEqual(record["counts"], counts)
                self.assertEqual(response.context["total_plates"], sum(counts.values()))
                self.assertEqual(
                    response.context["segment_totals"],
                    {
                        "GF": counts["GF"],
                        "ASSINATURA": counts["MEOO"],
                        "RAC": counts["RAC"],
                    },
                )
        response = self.report()
        self.assertEqual(response.context["total_plates"], 34)
        self.assertEqual(
            response.context["segment_totals"], {"GF": 7, "ASSINATURA": 4, "RAC": 23}
        )
        self.assertNotIn(str(self.south.pk), dict(response.context["regions"]))
        self.assertEqual(
            list(DailySnapshotItem.objects.order_by("pk").values()), before
        )
        self.assertEqual(Episode.objects.get(service_order="GF-1").region, self.south)
        self.supplier_a.refresh_from_db()
        self.assertEqual(self.supplier_a.region, self.south)
        response = self.report(regiao=str(self.north.pk), ramo="mecanica")
        link = reverse("vehicles:list") + "?fornecedor=" + self.supplier_a.tax_id
        self.assertIn(link, LinkCollector(response.content.decode()).links)
        self.assertEqual(self.client.get(link).context["filtered_plate_count"], 24)

    def test_ambiguous_or_missing_rac_region_keeps_gf_in_nde12(self):
        self.confirm(
            self.upload(
                self.rac_rows()
                + [self.row("RAX0001", "RAC-A-2", kind="RAC", region="NDE2")],
                "RAC",
            )
        )
        self.confirm(
            self.upload(
                self.mixed_rows()
                + [self.row("GFX0001", "GF-SEM-RAC", supplier="4", region="NDE12")]
            )
        )
        rows = self.records(self.report())
        self.assertEqual(
            rows[str(self.south.pk), self.supplier_a.pk]["counts"],
            {"GF": 4, "MEOO": 2, "RAC": 0},
        )
        self.assertEqual(
            rows[str(self.north.pk), self.supplier_a.pk]["counts"]["GF"], 0
        )
        self.assertEqual(
            rows[str(self.south.pk), self.supplier_legacy.pk]["counts"]["GF"], 1
        )
        self.assertEqual(self.report().context["total_plates"], 36)

    def test_explicit_gf_districts_and_rac_nde12_are_not_reassigned(self):
        rac = self.rac_rows()
        for row in rac[:18]:
            row[2] = "NDE4"
        rac.append(
            self.row("RAX0001", "RAC-NDE12", supplier="3", kind="RAC", region="NDE12")
        )
        self.confirm(self.upload(rac, "RAC"))
        mixed = self.mixed_rows()
        for row in mixed[:6]:
            row[2] = "NDE3"
        self.confirm(self.upload(mixed))
        rows = self.records(self.report())
        self.assertEqual(
            rows[str(self.north.pk), self.supplier_a.pk]["counts"],
            {"GF": 4, "MEOO": 2, "RAC": 0},
        )
        self.assertEqual(
            rows[str(self.nde4.pk), self.supplier_a.pk]["counts"],
            {"GF": 0, "MEOO": 0, "RAC": 18},
        )
        self.assertEqual(
            rows[str(self.south.pk), self.supplier_b.pk]["counts"],
            {"GF": 0, "MEOO": 0, "RAC": 1},
        )

    def test_only_latest_confirmed_rac_base_identifies_the_subdivision(self):
        with patch(
            "imports_app.services.timezone.localdate",
            return_value=timezone.localdate() - timedelta(days=1),
        ):
            self.import_pair()
        rac = self.rac_rows()
        for row in rac[:18]:
            row[2] = "NDE4"
        preview = self.upload(rac, "RAC")
        self.assertEqual(self.north_row()["total"], 24)
        self.confirm(preview)
        rows = self.records(self.report())
        self.assertEqual(
            rows[str(self.nde4.pk), self.supplier_a.pk]["counts"],
            {"GF": 4, "MEOO": 2, "RAC": 18},
        )
        self.assertNotIn((str(self.north.pk), self.supplier_a.pk), rows)

    def test_aggregated_and_explicit_districts_do_not_create_false_movements(self):
        with patch(
            "imports_app.services.timezone.localdate",
            return_value=timezone.localdate() - timedelta(days=1),
        ):
            self.import_pair()
        mixed = self.mixed_rows()
        for row in mixed[:6]:
            row[2] = "NDE3"
        self.import_pair(mixed)
        self.assertEqual(self.north_row()["movement"], {"added": 0, "removed": 0})
        self.confirm(
            self.upload(
                [
                    *self.mixed_rows()[:2],
                    *self.mixed_rows()[4:5],
                    *self.mixed_rows()[6:],
                ]
            )
        )
        row = self.north_row()
        self.assertEqual(row["counts"], {"GF": 2, "MEOO": 1, "RAC": 18})
        self.assertEqual(row["movement"], {"added": 0, "removed": 3})

    def test_repeated_rac_and_gf_service_orders_do_not_duplicate_plates(self):
        rac = self.rac_rows()
        rac += [rac[0], self.row("RAC0001", "RAC-EXTRA", kind="RAC", region="NDE3")]
        mixed = self.mixed_rows()
        mixed += [mixed[0], self.row("GFA0001", "GF-EXTRA", region="NDE12")]
        self.confirm(self.upload(rac, "RAC"))
        self.confirm(self.upload(mixed))
        self.assertEqual(self.north_row()["counts"], {"GF": 4, "MEOO": 2, "RAC": 18})

    def test_assigned_gf_portfolio_uses_rac_reference_without_exposing_rac_plates(self):
        self.import_pair()
        viewer = get_user_model().objects.create_user(
            "nde12_viewer", email="nde12.fixture@localiza.com"
        )
        viewer.user_permissions.add(*self.owner.user_permissions.all())
        CorporateIdentity.objects.create(
            user=viewer, email=viewer.email, verified_at=timezone.now()
        )
        Episode.objects.filter(service_order__in=["GF-1", "AS-1"]).update(
            assigned_to=viewer
        )
        self.client.force_login(viewer)
        response = self.report(regiao=str(self.north.pk))
        self.assertEqual(
            self.north_row(response)["counts"], {"GF": 1, "MEOO": 1, "RAC": 0}
        )
        self.assertEqual(response.context["total_plates"], 2)
        self.assertNotContains(response, self.supplier_b.display_name)
        self.assertNotContains(response, "RAC0001")

    def test_incomplete_rac_reference_does_not_guess_the_subdivision(self):
        self.import_pair()
        rac = DailySnapshot.objects.get(segment="RAC")
        for captured, stock in ((False, rac.stock), (True, rac.stock + 1)):
            with self.subTest(captured=captured):
                DailySnapshot.objects.filter(pk=rac.pk).update(
                    attribution_captured=captured, stock=stock
                )
                row = self.records(self.report())[
                    str(self.south.pk), self.supplier_a.pk
                ]
                self.assertEqual(row["counts"], {"GF": 4, "MEOO": 2, "RAC": 0})

    def test_legacy_gf_episode_fallback_uses_the_same_rac_subdivision(self):
        self.import_pair()
        DailySnapshot.objects.filter(segment__in=["GF", "MEOO"]).update(
            attribution_captured=False
        )
        self.assertEqual(self.north_row()["counts"], {"GF": 4, "MEOO": 2, "RAC": 18})

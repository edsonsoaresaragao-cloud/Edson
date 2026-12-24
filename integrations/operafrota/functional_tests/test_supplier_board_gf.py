from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from corporate_access.models import CorporateIdentity
from tracking.models import DailySnapshot, Episode
from . import test_supplier_board as fixtures
from .test_technician_filters import LinkCollector


class SupplierBoardGFTests(TestCase):
    supplier = fixtures.SupplierBoardTests.supplier
    episode = fixtures.SupplierBoardTests.episode
    row = fixtures.SupplierBoardTests.row
    upload = fixtures.SupplierBoardTests.upload
    confirm = fixtures.SupplierBoardTests.confirm
    report = fixtures.SupplierBoardTests.report
    records = fixtures.SupplierBoardTests.records

    def setUp(self):
        fixtures.SupplierBoardTests.setUp(self)
        self.north.code = "NDE3"
        self.north.save()
        self.south.code = "NDE12"
        self.south.save()

    def mixed_rows(self, region="NDE3"):
        return [
            self.row(f"GFA{index:04d}", f"GF-{index}", region=region)
            for index in range(1, 5)
        ] + [
            self.row("ASN0001", "AS-1", kind="MEO", region=region),
            self.row("ASN0002", "AS-2", kind="ASSINATURA", region=region),
        ]

    def rac_rows(self):
        return [
            self.row(f"RAC{index:04d}", f"RAC-{index}", kind="RAC", region="NDE3")
            for index in range(1, 19)
        ]

    def import_pair(self, mixed=None):
        self.confirm(self.upload(self.rac_rows(), "RAC"))
        self.confirm(self.upload(self.mixed_rows() if mixed is None else mixed))

    def north_row(self, response=None):
        return self.records(response or self.report(regiao=str(self.north.pk)))[
            str(self.north.pk), self.supplier_a.pk
        ]

    def test_gf_upload_splits_segments_and_filters_by_sheet_distrital(self):
        self.supplier_a.region = self.south
        self.supplier_a.save()
        mixed = self.mixed_rows() + [
            self.row("GFB0001", "GF-SUL", region="NDE12"),
            self.row("ASB0001", "AS-SUL", kind="MEOO", region="NDE12"),
        ]
        self.import_pair(mixed)
        response = self.report(regiao=str(self.north.pk), ramo="mecanica")
        self.assertEqual(
            self.north_row(response)["counts"], {"GF": 4, "MEOO": 2, "RAC": 18}
        )
        self.assertEqual(response.context["total_plates"], 24)
        self.assertEqual(
            response.context["segment_totals"], {"RAC": 18, "GF": 4, "ASSINATURA": 2}
        )
        south = self.report(regiao=str(self.south.pk))
        self.assertEqual(south.context["total_plates"], 2)
        self.assertEqual(
            south.context["segment_totals"], {"RAC": 0, "GF": 1, "ASSINATURA": 1}
        )
        self.assertEqual(Episode.objects.get(service_order="GF-1").region, self.north)
        link = (
            reverse("vehicles:list")
            + "?fornecedor="
            + self.supplier_a.tax_id
            + "&regiao="
            + str(self.north.pk)
        )
        self.assertIn(link, LinkCollector(response.content.decode()).links)

    def test_confirmed_gf_counts_keep_saved_segment_supplier_and_distrital(self):
        self.import_pair()
        imported = Episode.objects.get(service_order="GF-1")
        imported.region = self.south
        imported.supplier = self.supplier_b
        imported.bi_present = False
        imported.closed_at = timezone.now()
        imported.save()
        imported.vehicle.segment = "MEOO"
        imported.vehicle.save()
        subscription = Episode.objects.get(service_order="AS-1")
        subscription.closed_at = timezone.now()
        subscription.save()
        self.episode("MAN0001", self.supplier_a)
        self.episode("MAN0002", self.supplier_a, segment="MEOO")
        response = self.report(regiao=str(self.north.pk))
        row = self.north_row(response)
        self.assertEqual(row["counts"], {"GF": 4, "MEOO": 2, "RAC": 18})
        self.assertEqual(row["plates"]["GF"], {f"GFA{i:04d}" for i in range(1, 5)})
        self.assertEqual(row["plates"]["MEOO"], {"ASN0001", "ASN0002"})
        self.assertEqual(response.context["total_plates"], 24)
        self.assertFalse(self.records(self.report(regiao=str(self.south.pk))))

    def test_gf_duplicates_and_multiple_ss_count_each_plate_once(self):
        mixed = self.mixed_rows()
        mixed += [mixed[0], self.row("GFA0001", "GF-EXTRA", region="NDE3")]
        self.import_pair(mixed)
        self.assertEqual(self.north_row()["counts"], {"GF": 4, "MEOO": 2, "RAC": 18})
        self.assertEqual(DailySnapshot.objects.get(segment="GF").stock, 5)

    def test_new_confirmed_gf_upload_refreshes_counts_and_previous_day_movements(self):
        today = timezone.localdate()
        with patch(
            "imports_app.services.timezone.localdate",
            return_value=today - timedelta(days=1),
        ):
            self.import_pair()
        self.import_pair()
        rac_before = list(
            DailySnapshot.objects.filter(segment="RAC").order_by("pk").values()
        )
        mixed = [*self.mixed_rows()[:2], self.mixed_rows()[4]]
        preview = self.upload(mixed)
        self.assertEqual(self.north_row()["total"], 24)
        self.confirm(preview)
        row = self.north_row()
        self.assertEqual(row["counts"], {"GF": 2, "MEOO": 1, "RAC": 18})
        self.assertEqual(row["movement"], {"added": 0, "removed": 3})
        self.confirm(
            self.upload([self.row("GFB0001", "GF-NOVA", region="NDE3"), mixed[2]])
        )
        row = self.north_row()
        self.assertEqual(row["counts"], {"GF": 1, "MEOO": 1, "RAC": 18})
        self.assertEqual(row["movement"], {"added": 1, "removed": 5})
        self.assertEqual(
            list(DailySnapshot.objects.filter(segment="RAC").order_by("pk").values()),
            rac_before,
        )

    def test_complete_zero_gf_base_does_not_fall_back_to_manual_episodes(self):
        self.import_pair(
            self.mixed_rows()
            + [self.row("GFB0001", "GF-B", supplier="3", region="NDE3")]
        )
        self.confirm(self.upload(self.mixed_rows()[4:]))
        self.episode("MAN0001", self.supplier_b)
        response = self.report(regiao=str(self.north.pk))
        self.assertEqual(DailySnapshot.objects.get(segment="GF").stock, 0)
        self.assertEqual(
            self.north_row(response)["counts"], {"GF": 0, "MEOO": 2, "RAC": 18}
        )
        self.assertNotIn(
            (str(self.north.pk), self.supplier_b.pk), self.records(response)
        )

    def test_legacy_partial_bases_keep_current_fallback_and_ignore_future_bases(self):
        self.import_pair()
        self.episode("MAN0001", self.supplier_a)
        self.episode("MAN0002", self.supplier_a, segment="MEOO")
        DailySnapshot.objects.create(
            segment="GF",
            snapshot_date=timezone.localdate() + timedelta(days=1),
            stock=0,
            attribution_captured=True,
        )
        self.assertEqual(self.north_row()["counts"]["GF"], 4)
        latest = DailySnapshot.objects.get(
            segment="GF", snapshot_date=timezone.localdate()
        )
        latest.items.first().delete()
        self.assertEqual(self.north_row()["counts"], {"GF": 5, "MEOO": 2, "RAC": 18})
        DailySnapshot.objects.filter(segment="MEOO").update(attribution_captured=False)
        self.assertEqual(self.north_row()["counts"]["MEOO"], 3)

    def test_gf_snapshot_counts_respect_assigned_portfolio_and_deleted_vehicles(self):
        self.import_pair()
        viewer = self.other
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
        vehicle = Episode.objects.get(service_order="GF-1").vehicle
        vehicle.is_deleted = True
        vehicle.save()
        self.assertEqual(self.north_row()["counts"]["GF"], 0)

    def test_rac_keeps_its_current_episode_counts(self):
        self.import_pair()
        removed = Episode.objects.get(service_order="RAC-1")
        removed.bi_present = False
        removed.save()
        self.episode("RAC9999", self.supplier_a, segment="RAC")
        row = self.north_row()
        self.assertEqual(row["counts"], {"GF": 4, "MEOO": 2, "RAC": 18})
        self.assertIn("RAC9999", row["plates"]["RAC"])
        self.assertNotIn("RAC0001", row["plates"]["RAC"])

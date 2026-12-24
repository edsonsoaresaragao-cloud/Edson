from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from corporate_access.models import CorporateIdentity
from suppliers.models import NPSResponse
from tracking.models import DailySnapshot, DailySnapshotItem, Episode
from . import test_supplier_board as fixtures
from .test_technician_filters import LinkCollector


class SupplierBoardBITests(TestCase):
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

    def mixed_rows(self):
        return [
            self.row(f"GFA{index:04d}", f"GF-{index}", region="NDE12")
            for index in range(1, 5)
        ] + [
            self.row(
                f"ASN{index:04d}", f"AS-{index}", kind="ASSINATURA", region="NDE12"
            )
            for index in range(1, 3)
        ]

    def rac_rows(self):
        return [
            self.row(f"RAC{index:04d}", f"RAC-{index}", kind="RAC", region="NDE3")
            for index in range(1, 19)
        ]

    def import_pair(self, mixed=None, rac=None):
        self.confirm(self.upload(self.mixed_rows() if mixed is None else mixed))
        self.confirm(self.upload(self.rac_rows() if rac is None else rac, "RAC"))

    def registered_row(self, response=None):
        return self.records(response or self.report(regiao=str(self.north.pk)))[
            str(self.north.pk), self.supplier_a.pk
        ]

    def test_two_real_bi_uploads_consolidate_all_segments_in_registered_nde(self):
        self.import_pair()
        response = self.report(regiao=str(self.north.pk), ramo="mecanica")
        row = self.registered_row(response)
        self.assertEqual(row["counts"], {"GF": 4, "MEOO": 2, "RAC": 18})
        self.assertEqual(row["total"], 24)
        self.assertEqual(response.context["total_plates"], 24)
        self.assertEqual(
            response.context["segment_totals"], {"RAC": 18, "GF": 4, "ASSINATURA": 2}
        )
        self.assertFalse(self.records(self.report(regiao=str(self.south.pk))))
        self.assertEqual(Episode.objects.get(service_order="GF-1").region, self.south)
        self.assertEqual(
            DailySnapshotItem.objects.get(service_order="GF-1").region, self.south
        )
        link = reverse("vehicles:list") + "?fornecedor=" + self.supplier_a.tax_id
        self.assertIn(link, LinkCollector(response.content.decode()).links)
        monitoring = self.client.get(link)
        self.assertEqual(monitoring.context["filtered_plate_count"], 24)

    def test_multiple_ss_and_repeated_excel_rows_count_each_plate_once(self):
        mixed = self.mixed_rows()
        mixed += [mixed[0], self.row("GFA0001", "GF-EXTRA", region="NDE3")]
        self.import_pair(mixed=mixed)
        row = self.registered_row()
        self.assertEqual(row["counts"], {"GF": 4, "MEOO": 2, "RAC": 18})
        self.assertEqual(row["total"], 24)
        self.assertEqual(DailySnapshot.objects.get(segment="GF").stock, 5)

    def test_board_uses_saved_bi_segment_and_membership_not_manual_or_nps_data(self):
        self.import_pair()
        self.episode("MAN0001", self.supplier_a)
        imported = Episode.objects.get(service_order="GF-1")
        imported.closed_at = timezone.now()
        imported.bi_present = False
        imported.save()
        imported.vehicle.segment = "RAC"
        imported.vehicle.save()
        NPSResponse.objects.create(
            supplier=self.supplier_a,
            response_date=timezone.localdate(),
            score=10,
            plate="NPS9999",
            normalized_plate="NPS9999",
            source_key="nps-is-not-daily-bi",
        )
        before = list(DailySnapshotItem.objects.order_by("pk").values())
        row = self.registered_row()
        self.assertEqual(row["counts"], {"GF": 4, "MEOO": 2, "RAC": 18})
        self.assertEqual(row["total"], 24)
        self.assertEqual(
            list(DailySnapshotItem.objects.order_by("pk").values()), before
        )

    def test_supplier_registration_controls_region_and_missing_region_is_not_inferred(
        self,
    ):
        self.import_pair()
        self.supplier_a.region = self.south
        self.supplier_a.save()
        self.assertEqual(
            self.report(regiao=str(self.north.pk)).context["total_plates"], 0
        )
        row = self.records(self.report(regiao=str(self.south.pk)))[
            str(self.south.pk), self.supplier_a.pk
        ]
        self.assertEqual(row["total"], 24)
        self.supplier_a.region = None
        self.supplier_a.save()
        self.assertEqual(
            self.report(regiao=str(self.north.pk)).context["total_plates"], 0
        )
        self.assertEqual(self.report(regiao="none").context["total_plates"], 24)

    def test_movements_use_previous_day_and_latest_same_day_bases_by_cnpj(self):
        today = timezone.localdate()
        with patch(
            "imports_app.services.timezone.localdate",
            return_value=today - timedelta(days=1),
        ):
            self.import_pair()
        mixed = [*self.mixed_rows()[:2], self.mixed_rows()[4]]
        self.import_pair(mixed=mixed)
        row = self.registered_row()
        self.assertEqual(row["counts"], {"GF": 2, "MEOO": 1, "RAC": 18})
        self.assertEqual(row["movement"], {"added": 0, "removed": 3})
        self.confirm(
            self.upload([self.row("GFB0001", "GF-NOVA", region="NDE12"), mixed[2]])
        )
        row = self.registered_row()
        self.assertEqual(row["counts"], {"GF": 1, "MEOO": 1, "RAC": 18})
        self.assertEqual(row["movement"], {"added": 1, "removed": 5})
        current = DailySnapshot.objects.get(segment="MEOO", snapshot_date=today)
        current.items.all().delete()
        current.stock = 0
        current.save()
        self.assertEqual(self.registered_row()["counts"]["MEOO"], 0)

    def test_changed_bi_district_does_not_create_false_entries_or_deliveries(self):
        today = timezone.localdate()
        with patch(
            "imports_app.services.timezone.localdate",
            return_value=today - timedelta(days=1),
        ):
            self.import_pair()
        mixed, rac = self.mixed_rows(), self.rac_rows()
        for row in mixed:
            row[2] = "NDE3"
        for row in rac:
            row[2] = "NDE12"
        self.import_pair(mixed=mixed, rac=rac)
        row = self.registered_row()
        self.assertEqual(row["total"], 24)
        self.assertEqual(row["movement"], {"added": 0, "removed": 0})

    def test_confirmed_bi_totals_still_follow_the_authorized_portfolio(self):
        self.import_pair()
        viewer = self.other
        viewer.user_permissions.add(*self.owner.user_permissions.all())
        CorporateIdentity.objects.create(
            user=viewer, email=viewer.email, verified_at=timezone.now()
        )
        Episode.objects.filter(service_order__in=["GF-1", "RAC-1"]).update(
            assigned_to=viewer
        )
        self.client.force_login(viewer)
        response = self.report(regiao=str(self.north.pk))
        row = self.registered_row(response)
        self.assertEqual(row["counts"], {"GF": 1, "MEOO": 0, "RAC": 1})
        self.assertEqual(response.context["total_plates"], 2)

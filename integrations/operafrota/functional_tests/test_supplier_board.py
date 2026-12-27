from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from corporate_access.models import CorporateIdentity
from tracking.models import DailySnapshot, Episode
from . import test_monitoring_import_sync as imports
from . import test_technician_filters as fixtures


class SupplierBoardTests(TestCase):
    supplier = fixtures.TechnicianFilterTests.supplier
    episode = fixtures.TechnicianFilterTests.episode
    row = imports.MonitoringImportSyncTests.row
    upload = imports.MonitoringImportSyncTests.upload
    confirm = imports.MonitoringImportSyncTests.confirm

    def setUp(self):
        fixtures.TechnicianFilterTests.setUp(self)
        DailySnapshot.objects.all().delete()
        self.supplier_a.activity_branch = "Mecânica"
        self.supplier_a.save()
        self.supplier_a2.activity_branch = "Funilaria/Pintura"
        self.supplier_a2.region = self.south
        self.supplier_a2.save()
        self.supplier_b.activity_branch = " mecânica "
        self.supplier_b.save()
        self.subscription = self.episode("ASG0001", self.supplier_a, segment="MEOO")
        self.rac = self.episode("RAC0001", self.supplier_a, segment="RAC")

    def report(self, **params):
        response = self.client.get(reverse("suppliers:board"), params)
        self.assertEqual(response.status_code, 200)
        return response

    def records(self, response):
        return {
            (region["id"], row["supplier"].pk if row["supplier"] else None): row
            for region in response.context["region_groups"]
            for branch in region["branches"].values()
            for row in branch["rows"]
        }

    def current_rows(self, segment):
        return list(
            Episode.objects.filter(
                bi_present=True, closed_at__isnull=True, vehicle__segment=segment
            ).values_list("vehicle__plate", "service_order", "region_id", "supplier_id")
        )

    def bases(self, previous=None, current=None):
        for segment in ("GF", "RAC", "MEOO"):
            present = self.current_rows(segment)
            before = (previous or {}).get(segment, present)
            after = (current or {}).get(segment, present)
            for days, items in ((5, before), (0, after)):
                snapshot = DailySnapshot.objects.create(
                    segment=segment,
                    snapshot_date=timezone.localdate() - timedelta(days=days),
                    stock=len(items),
                    attribution_captured=True,
                )
                for plate, order, region, supplier in items:
                    snapshot.items.create(
                        plate=plate,
                        service_order=order,
                        region_id=region,
                        supplier_id=supplier,
                    )

    def test_counts_are_unique_current_plates_and_exclude_empty_suppliers(self):
        duplicate = Episode.objects.get(pk=self.a1.pk)
        duplicate.pk = None
        duplicate.service_order = "SECOND-SS"
        duplicate.save()
        for plate, closed in (("OLD0001", False), ("CLS0001", True)):
            episode = self.episode(plate, self.supplier_a)
            episode.bi_present = closed
            episode.closed_at = timezone.now() if closed else None
            episode.save()
        empty = self.supplier("6", "Oficina sem placas", self.owner)
        response = self.report()
        record = self.records(response)[str(self.north.pk), self.supplier_a.pk]
        self.assertEqual(record["counts"], {"GF": 1, "MEOO": 1, "RAC": 1})
        self.assertEqual(record["total"], 3)
        self.assertIsNone(record["movement"])
        self.assertEqual(response.context["total_plates"], 8)
        self.assertEqual(
            response.context["segment_totals"], {"GF": 5, "ASSINATURA": 1, "RAC": 2}
        )
        self.assertNotIn((str(self.north.pk), empty.pk), self.records(response))
        self.assertNotContains(response, empty.display_name)
        self.assertContains(response, "Ramo não informado")
        self.assertContains(response, "Sem fornecedor")
        self.assertNotContains(response, "Movimentação entre bases")
        self.assertNotContains(response, "Sem comparação")
        self.assertContains(response, "Base anterior indisponível")

    def test_region_and_branch_filters_inherit_options_and_reject_invalid_values(self):
        north = self.report(regiao=str(self.north.pk), ramo=" MECANICA ")
        self.assertEqual(north.context["selected_branch"], "oficina mecanica")
        self.assertEqual(north.context["total_plates"], 4)
        self.assertNotIn("funilaria/pintura", dict(north.context["branches"]))
        self.assertEqual(len(north.context["region_groups"]), 1)
        south = self.report(regiao=str(self.south.pk), ramo="Funilaria/Pintura")
        self.assertEqual(south.context["total_plates"], 1)
        self.assertEqual(south.context["segment_totals"]["RAC"], 1)
        for params in (
            {"regiao": "invalid"},
            {"regiao": "9" * 100},
            {"ramo": "missing"},
            {"regiao": str(self.south.pk), "ramo": "mecanica"},
        ):
            with self.subTest(params=params):
                response = self.report(**params)
                self.assertEqual(response.context["total_plates"], 0)
                self.assertFalse(response.context["region_groups"])

    def test_empty_supplier_without_region_does_not_create_a_region_option(self):
        empty = self.supplier("6", "Sem região cadastrada", self.owner)
        empty.region = None
        empty.save()
        response = self.report(regiao="none", ramo="__none__")
        self.assertFalse(self.records(response))
        self.assertNotIn("none", dict(response.context["regions"]))
        self.assertEqual(response.context["total_plates"], 0)

    def test_region_uses_the_current_plate_base(self):
        extra = self.episode("SUL0001", self.supplier_a, region=self.south)
        response = self.report(regiao=str(self.south.pk), ramo="mecanica")
        row = self.records(response)[str(self.south.pk), self.supplier_a.pk]
        self.assertEqual(row["total"], 1)
        self.assertEqual(row["plates"]["GF"], {extra.vehicle.plate})

    def test_rows_with_only_subscription_or_rac_plates_remain_visible(self):
        self.a1.bi_present = False
        self.a1.save()
        self.rac.bi_present = False
        self.rac.save()
        response = self.report()
        row = self.records(response)[str(self.north.pk), self.supplier_a.pk]
        self.assertEqual(row["counts"], {"GF": 0, "MEOO": 1, "RAC": 0})
        self.assertEqual(row["total"], 1)
        self.subscription.bi_present = False
        self.subscription.save()
        self.rac.bi_present = True
        self.rac.save()
        row = self.records(self.report())[str(self.north.pk), self.supplier_a.pk]
        self.assertEqual(row["counts"], {"GF": 0, "MEOO": 0, "RAC": 1})

    def test_historical_only_regions_and_branches_disappear_from_filter_lists(self):
        from vehicles.models import Region

        old_region = Region.objects.create(name="Região antiga", code="ANTIGA")
        empty = self.supplier("6", "Fornecedor fora da base", self.owner)
        empty.region = old_region
        empty.activity_branch = "CHAVEIRO"
        empty.save()
        old = self.episode("OLD0001", empty, region=old_region)
        previous = self.current_rows("GF")
        old.bi_present = False
        old.save()
        self.bases(previous={"GF": previous})
        response = self.report()
        self.assertNotIn(str(old_region.pk), dict(response.context["regions"]))
        self.assertNotIn("chaveiro", dict(response.context["branches"]))
        self.assertNotIn("chaveiro", dict(response.context["all_branches"]))
        self.assertNotContains(response, empty.display_name)
        self.assertTrue(DailySnapshot.objects.filter(items__supplier=empty).exists())
        stale = self.report(regiao=str(old_region.pk), ramo="CHAVEIRO")
        self.assertFalse(stale.context["region_groups"])
        self.assertEqual(stale.context["total_plates"], 0)

    def test_authorization_covers_rows_counts_options_and_snapshots(self):
        self.bases()
        self.client.force_login(self.owner)
        response = self.report()
        records = self.records(response)
        self.assertNotIn((str(self.north.pk), self.supplier_b.pk), records)
        self.assertNotContains(response, self.supplier_b.display_name)
        self.assertNotContains(response, self.supplier_b.tax_id)
        self.assertEqual(response.context["total_plates"], 5)
        row = records[str(self.north.pk), self.supplier_a.pk]
        self.assertEqual(row["movement"], {"added": 0, "removed": 0})
        self.assertContains(response, self.supplier_legacy.display_name)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("suppliers:board")).status_code, 302)
        unauthorized = get_user_model().objects.create_user(
            "no_board", email="no.board@localiza.com"
        )
        CorporateIdentity.objects.create(
            user=unauthorized, email=unauthorized.email, verified_at=timezone.now()
        )
        self.client.force_login(unauthorized)
        self.assertEqual(self.client.get(reverse("suppliers:board")).status_code, 403)

    def test_current_rows_keep_movements_and_departed_suppliers_are_hidden(self):
        old = self.episode("OUT0001", self.supplier_a)
        previous = self.current_rows("GF")
        old.bi_present = False
        old.save()
        self.episode("NEW0001", self.supplier_a)
        self.b.bi_present = False
        self.b.save()
        self.bases(previous={"GF": previous})
        response = self.report(regiao=str(self.north.pk), ramo="mecanica")
        rows = self.records(response)
        self.assertEqual(
            rows[str(self.north.pk), self.supplier_a.pk]["movement"],
            {"added": 1, "removed": 1},
        )
        self.assertNotIn((str(self.north.pk), self.supplier_b.pk), rows)
        self.assertNotContains(response, self.supplier_b.display_name)
        self.assertTrue(
            all(base["ready"] for base in response.context["comparison_bases"])
        )

    def test_unrelated_private_segments_do_not_disable_authorized_comparisons(self):
        self.bases()
        DailySnapshot.objects.filter(segment="RAC").update(attribution_captured=False)
        viewer = get_user_model().objects.create_user(
            "single_plate", email="single.plate@localiza.com"
        )
        viewer.user_permissions.add(*self.owner.user_permissions.all())
        CorporateIdentity.objects.create(
            user=viewer, email=viewer.email, verified_at=timezone.now()
        )
        self.a1.assigned_to = viewer
        self.a1.save()
        self.client.force_login(viewer)
        response = self.report()
        row = self.records(response)[str(self.north.pk), self.supplier_a.pk]
        self.assertEqual(row["movement"], {"added": 0, "removed": 0})
        self.assertEqual(response.context["total_plates"], 1)
        self.assertEqual(
            [base["label"] for base in response.context["comparison_bases"]], ["GF"]
        )

    def test_supplier_and_region_transfers_use_saved_attribution(self):
        previous = self.current_rows("GF")
        self.a1.supplier = self.supplier_b
        self.a1.region = self.south
        self.a1.save()
        self.bases(previous={"GF": previous})
        rows = self.records(self.report())
        self.assertEqual(
            rows[str(self.north.pk), self.supplier_a.pk]["movement"],
            {"added": 0, "removed": 1},
        )
        moved = rows[str(self.south.pk), self.supplier_b.pk]
        self.assertEqual(moved["movement"], {"added": 1, "removed": 0})
        self.assertEqual(moved["total"], 1)

    def test_service_order_and_segment_changes_do_not_fake_plate_movements(self):
        before = self.current_rows("GF")
        self.a1.closed_at = timezone.now()
        self.a1.save()
        replacement = Episode.objects.get(pk=self.a1.pk)
        replacement.pk = None
        replacement.closed_at = None
        replacement.service_order = "NEW-SS"
        replacement.save()
        previous_rac = self.current_rows("RAC")
        replacement.vehicle.segment = "RAC"
        replacement.vehicle.save()
        self.bases(previous={"GF": before, "RAC": previous_rac})
        row = self.records(self.report())[str(self.north.pk), self.supplier_a.pk]
        self.assertEqual(row["movement"], {"added": 0, "removed": 0})
        self.assertEqual(row["counts"], {"GF": 0, "MEOO": 1, "RAC": 2})

    def test_legacy_missing_or_partial_bases_do_not_invent_movements(self):
        self.bases()
        base = DailySnapshot.objects.filter(segment="GF").earliest("snapshot_date")
        base.attribution_captured = False
        base.save()
        for action in ("legacy", "incomplete", "one_date"):
            with self.subTest(action=action):
                if action == "incomplete":
                    base.attribution_captured = True
                    base.stock += 1
                    base.save()
                elif action == "one_date":
                    base.delete()
                self.assertTrue(
                    all(
                        row["movement"] is None
                        for row in self.records(self.report()).values()
                    )
                )

    def test_duplicate_allocations_do_not_duplicate_the_overall_total(self):
        duplicate = Episode.objects.get(pk=self.a1.pk)
        duplicate.pk = None
        duplicate.service_order = "OTHER-SUPPLIER-SS"
        duplicate.supplier = self.supplier_b
        duplicate.region = self.south
        duplicate.save()
        response = self.report()
        self.assertEqual(response.context["total_plates"], 8)
        self.assertEqual(
            self.records(response)[str(self.south.pk), self.supplier_b.pk]["total"], 1
        )

    def test_confirmed_imports_capture_attribution_and_drive_real_movements(self):
        today = timezone.localdate()
        first = [
            self.row("IMP1A11", "FIRST"),
            self.row("ASG1A11", "SUB", kind="ASSINATURA"),
        ]
        rac = [self.row("RAC1A11", "RAC", kind="RAC")]
        with patch(
            "imports_app.services.timezone.localdate",
            return_value=today - timedelta(days=1),
        ):
            self.confirm(self.upload(first))
            self.confirm(self.upload(rac, "RAC"))
        self.confirm(self.upload([self.row("IMP2A22", "SECOND"), first[1]]))
        self.confirm(self.upload(rac, "RAC"))
        response = self.report(ramo="Mecânica")
        imported_region = str(Episode.objects.get(service_order="SECOND").region_id)
        row = self.records(response)[imported_region, self.supplier_a.pk]
        self.assertEqual(row["counts"], {"GF": 1, "MEOO": 1, "RAC": 1})
        self.assertEqual(row["movement"], {"added": 1, "removed": 1})
        for base in DailySnapshot.objects.all():
            self.assertTrue(base.attribution_captured)
            self.assertFalse(base.items.filter(region=None).exists())
            self.assertFalse(base.items.filter(supplier=None).exists())

    def test_navigation_adds_board_beside_monitoring_with_one_active_tab(self):
        response = self.report()
        html = response.content.decode()
        self.assertEqual(html.count('aria-current="page"'), 1)
        self.assertIn(reverse("suppliers:board"), html)
        self.assertLess(
            html.index(">Monitoramento</span>"),
            html.index(">Placas por fornecedor</span>"),
        )
        self.assertLess(
            html.index(">Placas por fornecedor</span>"),
            html.index(">Evolução dos fornecedores</span>"),
        )
        self.assertLess(
            html.index(">Evolução dos fornecedores</span>"),
            html.index(">Fornecedores</span>"),
        )

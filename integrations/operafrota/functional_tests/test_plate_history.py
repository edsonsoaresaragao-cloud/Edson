from datetime import timedelta
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.base import ContentFile
from django.test import TestCase
from django.utils import timezone
from openpyxl import Workbook

from corporate_access.models import CorporateIdentity
from imports_app.models import ImportJob
from imports_app.services import confirm
from tracking.models import DailySnapshot, DailySnapshotItem, Episode, Stage, Status
from vehicles.models import Region, Supplier, Vehicle


class FilteredPlateHistoryTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser(
            "history_admin", "history.admin@localiza.com", "Synthetic-History-12!"
        )
        self.owner = User.objects.create_user(
            "history_owner", email="history.owner@localiza.com", first_name="Ágata"
        )
        self.other = User.objects.create_user("history_other", first_name="Beto")
        self.owner.user_permissions.add(Permission.objects.get(codename="view_episode"))
        for user in [self.admin, self.owner]:
            CorporateIdentity.objects.create(
                user=user, email=user.email, verified_at=timezone.now()
            )
        self.north = Region.objects.create(name="Norte histórico", code="H-N")
        self.south = Region.objects.create(name="Sul histórico", code="H-S")
        self.a = self.supplier("1", "Oficina Ágata", self.owner)
        self.b = self.supplier("2", "Oficina Beto", self.other)
        self.c = self.supplier("3", "Oficina Sul", self.owner)
        self.stage = Stage.objects.create(name="Etapa histórica")
        self.status = Status.objects.create(name="Situação histórica", stage=self.stage)
        self.stay = self.episode("AAA1A11", self.a)
        self.exit = self.episode("BBB2B22", self.a, present=False)
        self.entry = self.episode("CCC3C33", self.a)
        self.foreign = self.episode("DDD4D44", self.b)
        self.rac = self.episode("EEE5E55", self.c, segment="RAC", region=self.south)
        self.today = timezone.localdate()
        self.gf_previous = self.snapshot("GF", 2, [self.stay, self.exit, self.foreign])
        self.gf_current = self.snapshot("GF", 0, [self.stay, self.entry, self.foreign])
        self.rac_previous = self.snapshot("RAC", 4, [self.rac])
        self.rac_current = self.snapshot("RAC", 1, [self.rac])
        self.client.force_login(self.admin)

    def supplier(self, number, name, owner):
        return Supplier.objects.create(
            tax_id=number * 14,
            legal_name=name,
            display_name=name,
            region=self.north,
            owner=owner,
        )

    def episode(self, plate, supplier, present=True, segment="GF", region=None):
        vehicle = Vehicle.objects.create(plate=plate, segment=segment)
        return Episode.objects.create(
            vehicle=vehicle,
            service_order="SS-" + plate,
            supplier=supplier,
            region=region or self.north,
            stage=self.stage,
            status=self.status,
            entry_at=timezone.now(),
            created_by=self.admin,
            bi_present=present,
        )

    def snapshot(self, segment, days_ago, episodes):
        base = DailySnapshot.objects.create(
            segment=segment,
            snapshot_date=self.today - timedelta(days=days_ago),
            stock=len(episodes),
            entries=999,
            exits=999,
        )
        DailySnapshotItem.objects.bulk_create(
            [
                DailySnapshotItem(
                    snapshot=base, plate=e.vehicle.plate, service_order=e.service_order
                )
                for e in episodes
            ]
        )
        return base

    def metrics(self, params=None, expected=(4, 4, 1, 1, 0)):
        response = self.client.get("/", params or {})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            tuple(
                response.context[key]
                for key in ("previous_stock", "total", "new", "finished", "net")
            ),
            expected,
        )
        self.assertNotContains(response, "Limpe os filtros de região")
        return response

    def test_actual_memberships_replace_global_totals_and_respect_each_segment_date(
        self,
    ):
        response = self.metrics()
        dates = {
            b["segment"]: (b["previous"], b["current"])
            for b in response.context["history_bases"]
        }
        self.assertEqual(
            dates,
            {
                "GF": (self.gf_previous.snapshot_date, self.gf_current.snapshot_date),
                "RAC": (
                    self.rac_previous.snapshot_date,
                    self.rac_current.snapshot_date,
                ),
            },
        )
        self.metrics({"segmento": "GF"}, (3, 3, 1, 1, 0))
        self.metrics({"segmento": "RAC"}, (1, 1, 0, 0, 0))

    def test_region_technician_supplier_and_segment_inherit_the_same_scope(self):
        self.metrics({"tecnico": "Ágata"}, (3, 3, 1, 1, 0))
        for supplier in [self.a.tax_id, "11.111.111/1111-11", "oficina agata"]:
            self.metrics(
                {
                    "regiao": self.north.pk,
                    "tecnico": "Ágata",
                    "fornecedor": supplier,
                    "segmento": "GF",
                },
                (2, 2, 1, 1, 0),
            )
        self.metrics({"regiao": self.south.pk, "tecnico": "Ágata"}, (1, 1, 0, 0, 0))
        self.metrics({"regiao": self.north.pk, "segmento": "RAC"}, (0, 0, 0, 0, 0))
        self.metrics({"regiao": "invalid", "segmento": "GF"}, (0, 0, 0, 0, 0))

    def test_exits_remain_visible_after_bi_absence_or_closure_and_balances_reconcile(
        self,
    ):
        self.exit.closed_at = timezone.now()
        self.exit.save()
        self.metrics({"fornecedor": self.a.tax_id}, (2, 2, 1, 1, 0))
        self.entry.bi_present = False
        self.entry.save()
        self.metrics({"fornecedor": self.a.tax_id}, (2, 1, 0, 1, -1))

    def test_restricted_user_gets_only_own_history_including_assigned_episodes(self):
        self.client.force_login(self.owner)
        self.metrics(expected=(3, 3, 1, 1, 0))
        self.metrics({"tecnico": "Beto"}, (0, 0, 0, 0, 0))
        self.metrics({"fornecedor": self.b.tax_id}, (0, 0, 0, 0, 0))
        self.foreign.assigned_to = self.owner
        self.foreign.save()
        self.metrics()

    def test_deleted_episodes_and_same_plate_with_foreign_service_order_do_not_leak(
        self,
    ):
        self.exit.is_deleted = True
        self.exit.save()
        self.metrics({"fornecedor": self.a.tax_id}, (1, 2, 1, 0, 1))
        # The plate alone does not authorize a different SS in a saved base.
        self.gf_previous.items.filter(plate=self.foreign.vehicle.plate).update(
            service_order="FOREIGN-SS"
        )
        self.foreign.assigned_to = self.owner
        self.foreign.save()
        self.client.force_login(self.owner)
        self.metrics(expected=(2, 4, 2, 0, 2))

    def test_unique_plates_and_highest_criticality_avoid_duplicate_service_order_counts(
        self,
    ):
        duplicate = Episode.objects.create(
            vehicle=self.stay.vehicle,
            service_order="SECOND-SS",
            supplier=self.a,
            region=self.north,
            stage=self.stage,
            status=self.status,
            entry_at=timezone.now(),
            created_by=self.admin,
            bi_idle_days=70,
            expected_at=timezone.now() - timedelta(hours=1),
        )
        self.stay.expected_at = duplicate.expected_at
        self.stay.save()
        DailySnapshotItem.objects.create(
            snapshot=self.gf_previous,
            plate=self.stay.vehicle.plate,
            service_order=duplicate.service_order,
        )
        self.gf_previous.stock += 1
        self.gf_previous.save()
        response = self.metrics()
        self.assertEqual(response.context["overdue"], 1)
        self.assertEqual(response.context["grave"], 1)
        self.assertEqual(
            sum(response.context[k] for k in ["baixa", "media", "alta", "grave"]), 4
        )

    def test_segment_transfer_preserves_previous_source_and_does_not_double_count_all_segments(
        self,
    ):
        self.stay.vehicle.segment = "RAC"
        self.stay.vehicle.save()
        self.metrics({"segmento": "GF"}, (3, 2, 1, 2, -1))
        self.metrics({"segmento": "RAC"}, (1, 2, 1, 0, 1))
        self.metrics()

    def test_current_assignment_is_used_consistently_for_historical_attribution(self):
        self.a.owner = self.other
        self.a.save()
        self.metrics({"tecnico": "Beto"}, (3, 3, 1, 1, 0))
        self.metrics({"tecnico": "Ágata"}, (1, 1, 0, 0, 0))

    def test_missing_or_incomplete_baselines_are_not_replaced_with_zero_or_segment_totals(
        self,
    ):
        self.rac_previous.items.all().delete()
        self.metrics({"segmento": "GF"}, (3, 3, 1, 1, 0))
        response = self.client.get("/")
        self.assertIsNone(response.context["previous_stock"])
        self.assertIsNone(response.context["net"])
        self.assertContains(
            response, "Histórico ainda sem duas bases detalhadas para RAC"
        )
        self.gf_previous.delete()
        response = self.client.get("/", {"segmento": "GF"})
        self.assertIsNone(response.context["new"])
        self.assertEqual(response.context["total"], 3)

    def test_empty_previous_base_is_a_real_zero(self):
        self.gf_previous.items.all().delete()
        self.gf_previous.stock = 0
        self.gf_previous.save()
        self.metrics({"segmento": "GF"}, (0, 3, 3, 0, 3))

    def test_archived_unrelated_segment_does_not_block_available_history(self):
        DailySnapshot.objects.filter(segment="RAC").delete()
        self.rac.bi_present = False
        self.rac.save()
        self.metrics(expected=(3, 3, 1, 1, 0))

    def test_two_real_imports_feed_filtered_counts_without_reimporting_history(self):
        DailySnapshot.objects.all().delete()
        for day, episodes in [
            (self.today - timedelta(days=1), [self.stay, self.exit]),
            (self.today, [self.stay, self.entry]),
        ]:
            book = Workbook()
            sheet = book.active
            sheet.append(
                [
                    "Placa",
                    "SS",
                    "Distrital",
                    "Etapa Primária",
                    "Tempo Parado (dias)",
                    "Nome Fornecedor",
                    "CNPJ Fornecedor",
                ]
            )
            for e in episodes:
                sheet.append(
                    [
                        e.vehicle.plate,
                        e.service_order,
                        self.north.code,
                        self.stage.name,
                        10,
                        self.a.display_name,
                        self.a.tax_id,
                    ]
                )
            output = BytesIO()
            book.save(output)
            job = ImportJob.objects.create(
                segment="GF", user=self.admin, original_name="history-fixture.xlsx"
            )
            job.stored_file.save("history-fixture.xlsx", ContentFile(output.getvalue()))
            with patch("imports_app.services.timezone.localdate", return_value=day):
                confirm(job, "", self.admin)
        self.metrics({"tecnico": "Ágata", "segmento": "GF"}, (2, 2, 1, 1, 0))

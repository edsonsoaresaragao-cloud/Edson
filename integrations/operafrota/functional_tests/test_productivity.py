from datetime import datetime, time, timedelta, timezone as datetime_timezone
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone

from suppliers.models import SupplierVisit
from tracking.models import Episode
from . import test_technician_filters as fixtures


class ProductivityTests(TestCase):
    supplier = fixtures.TechnicianFilterTests.supplier
    episode = fixtures.TechnicianFilterTests.episode

    def setUp(self):
        self.now = timezone.make_aware(
            datetime.combine(timezone.localdate(), time(hour=12))
        )
        # Create sessions and fixture data on the same clock used by the requests.
        self.enterContext(
            patch("django.utils.timezone.now", side_effect=lambda: self.now)
        )
        fixtures.TechnicianFilterTests.setUp(self)

    def rows(self, params=None):
        with patch("dashboards.views.timezone.now", return_value=self.now):
            response = self.client.get("/", {"tab": "prod", **(params or {})})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["active_tab"], "prod")
        return {row["name"]: row for row in response.context["by_owner"]}

    def test_plate_updates_and_supplier_portfolio_are_distinct_metrics(self):
        self.episode("TST1A01", self.supplier_a)
        self.episode("TST1A02", self.supplier_a)
        row = self.rows({"tecnico": fixtures.TECHNICIAN})[fixtures.TECHNICIAN]
        self.assertEqual(row["plates"], 4)
        self.assertEqual(row["portfolio"], 2)
        self.assertEqual(row["pending"], 4)
        self.assertEqual(row["updated"], 0)
        self.assertEqual(row["visits_30"], 1)
        north = self.rows({"tecnico": fixtures.TECHNICIAN, "regiao": self.north.pk})[
            fixtures.TECHNICIAN
        ]
        self.assertEqual((north["plates"], north["portfolio"]), (3, 1))

    def test_multiple_service_orders_count_a_plate_once_and_use_the_worst_deadline(
        self,
    ):
        self.a1.last_update_at = self.now
        self.a1.next_action_at = self.now + timedelta(days=1)
        self.a1.save()
        self.a2.last_update_at = self.now - timedelta(days=1)
        self.a2.next_action_at = self.now + timedelta(days=1)
        self.a2.save()
        duplicate = Episode.objects.create(
            vehicle=self.a1.vehicle,
            service_order="SECOND-SS",
            region=self.north,
            supplier=self.supplier_a,
            stage=self.stage,
            status=self.status,
            entry_at=self.now,
            created_by=self.admin,
        )
        row = self.rows({"tecnico": fixtures.TECHNICIAN})[fixtures.TECHNICIAN]
        self.assertEqual((row["plates"], row["updated"], row["pending"]), (2, 1, 1))
        self.assertEqual((row["on_time"], row["overdue_monitoring"]), (1, 0))
        duplicate.last_update_at = self.now
        duplicate.next_action_at = self.now - timedelta(minutes=1)
        duplicate.save()
        row = self.rows({"tecnico": fixtures.TECHNICIAN})[fixtures.TECHNICIAN]
        self.assertEqual((row["plates"], row["updated"], row["pending"]), (2, 1, 1))
        self.assertEqual((row["on_time"], row["overdue_monitoring"]), (1, 1))

    def test_all_filters_constrain_the_metrics_and_visits_without_multiplying_them(
        self,
    ):
        self.episode("TST1A03", self.supplier_a)
        for offset in [-10, -31, 1]:
            SupplierVisit.objects.create(
                supplier=self.supplier_a,
                visited_at=timezone.localdate() + timedelta(days=offset),
                visited_by=self.admin,
            )
        row = self.rows(
            {
                "regiao": self.north.pk,
                "tecnico": fixtures.TECHNICIAN,
                "fornecedor": self.supplier_a.tax_id,
                "segmento": "GF",
            }
        )[fixtures.TECHNICIAN]
        self.assertEqual((row["plates"], row["portfolio"], row["visits_30"]), (2, 1, 2))
        row = self.rows(
            {"regiao": self.south.pk, "tecnico": fixtures.TECHNICIAN, "segmento": "RAC"}
        )[fixtures.TECHNICIAN]
        self.assertEqual((row["plates"], row["portfolio"], row["visits_30"]), (1, 1, 0))
        self.assertEqual(self.rows({"regiao": self.north.pk, "segmento": "RAC"}), {})

    @override_settings(TIME_ZONE="America/Fortaleza")
    def test_today_uses_the_local_calendar_day(self):
        self.now = datetime(2026, 12, 18, 0, 30, tzinfo=datetime_timezone.utc)
        self.a1.last_update_at = datetime(
            2026, 12, 17, 23, 0, tzinfo=datetime_timezone.utc
        )
        self.a1.save()
        self.a2.last_update_at = datetime(
            2026, 12, 17, 1, 0, tzinfo=datetime_timezone.utc
        )
        self.a2.save()
        row = self.rows({"tecnico": fixtures.TECHNICIAN})[fixtures.TECHNICIAN]
        self.assertEqual((row["updated"], row["pending"]), (1, 1))

    def test_authorized_portfolio_and_unassigned_plates_are_preserved(self):
        row = self.rows({"tecnico": "Sem responsável"})["Sem responsável"]
        self.assertEqual((row["plates"], row["portfolio"], row["visits_30"]), (1, 0, 0))
        self.client.force_login(self.owner)
        rows = self.rows()
        self.assertEqual(set(rows), {fixtures.TECHNICIAN, fixtures.LEGACY})
        self.assertEqual(rows[fixtures.TECHNICIAN]["portfolio"], 2)
        self.assertEqual(self.rows({"tecnico": fixtures.OTHER}), {})

    def test_inactive_episodes_do_not_add_suppliers_or_plates(self):
        self.a2.closed_at = self.now
        self.a2.save()
        row = self.rows({"tecnico": fixtures.TECHNICIAN})[fixtures.TECHNICIAN]
        self.assertEqual((row["plates"], row["portfolio"]), (1, 1))
        self.a1.bi_present = False
        self.a1.save()
        self.assertEqual(self.rows({"tecnico": fixtures.TECHNICIAN}), {})
        response = self.client.get("/", {"tab": "prod", "tecnico": fixtures.TECHNICIAN})
        self.assertContains(response, 'colspan="8"')

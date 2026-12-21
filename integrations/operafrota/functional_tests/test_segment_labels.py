import csv
from io import StringIO

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from imports_app.services import preview
from tracking.models import DailySnapshot, Episode
from vehicles.forms import VehicleForm
from . import test_monitoring_import_sync as import_fixtures
from . import test_technician_filters as fixtures


class SegmentLabelsTests(TestCase):
    supplier = fixtures.TechnicianFilterTests.supplier
    episode = fixtures.TechnicianFilterTests.episode
    row = import_fixtures.MonitoringImportSyncTests.row
    upload = import_fixtures.MonitoringImportSyncTests.upload
    confirm = import_fixtures.MonitoringImportSyncTests.confirm

    def setUp(self):
        fixtures.TechnicianFilterTests.setUp(self)
        self.subscription = self.episode("ASG0001", self.supplier_a, segment="MEOO")

    def monitoring(self, **filters):
        response = self.client.get(
            reverse("vehicles:list"), {"fornecedor": self.supplier_a.tax_id, **filters}
        )
        self.assertEqual(response.status_code, 200)
        return response

    def test_segment_totals_count_each_plate_once_before_pagination(self):
        for index in range(26):
            self.episode("CNT" + str(index).zfill(4), self.supplier_a)
        self.episode("RAC0001", self.supplier_a, segment="RAC")
        duplicate = Episode.objects.get(pk=self.subscription.pk)
        duplicate.pk = None
        duplicate.service_order = "SECOND-SUBSCRIPTION-SS"
        duplicate.bi_idle_days = 999
        duplicate.save()
        for page in (1, 2):
            with self.subTest(page=page):
                response = self.monitoring(page=page)
                self.assertEqual(response.context["page"].number, page)
                self.assertEqual(response.context["page"].paginator.count, 30)
                self.assertEqual(response.context["filtered_plate_count"], 29)
                self.assertEqual(
                    response.context["filtered_segment_counts"],
                    {"RAC": 1, "GF": 27, "ASSINATURA": 1},
                )
        response = self.monitoring(segmento="GF", tecnico=fixtures.TECHNICIAN)
        self.assertEqual(response.context["filtered_plate_count"], 27)
        self.assertEqual(
            response.context["filtered_segment_counts"],
            {"RAC": 0, "GF": 27, "ASSINATURA": 0},
        )
        response = self.monitoring(q=self.subscription.service_order)
        self.assertEqual(response.context["filtered_plate_count"], 1)
        self.assertEqual(
            response.context["filtered_segment_counts"],
            {"RAC": 0, "GF": 0, "ASSINATURA": 1},
        )

    def test_subscription_filters_accept_legacy_codes_and_the_new_name(self):
        for value in ("MEOO", "MEO", "ASSINATURA", " assinatura "):
            with self.subTest(value=value):
                response = self.monitoring(segmento=value)
                self.assertEqual(response.context["selected_segment"], "MEOO")
                self.assertEqual(response.context["filtered_plate_count"], 1)
                options = response.context["filter_data"]["fields"]["segmento"]
                self.assertEqual(
                    next(option["text"] for option in options if option["value"] == "MEOO"),
                    "ASSINATURA",
                )
                dashboard = self.client.get("/", {"segmento": value})
                self.assertEqual(dashboard.context["total"], 1)
                self.assertEqual(dashboard.context["selected_segment"], "MEOO")
        self.assertEqual(dict(VehicleForm().fields["segment"].choices)["MEOO"], "ASSINATURA")
        self.subscription.vehicle.refresh_from_db()
        self.assertEqual(self.subscription.vehicle.segment, "MEOO")
        self.assertEqual(self.subscription.vehicle.get_segment_display(), "ASSINATURA")

    def test_badges_and_csv_use_the_subscription_label(self):
        paths = [
            reverse("tracking:detail", args=[self.subscription.pk]),
            reverse("tracking:quick_update", args=[self.subscription.pk]),
        ]
        for path in paths:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertContains(response, "ASSINATURA</span>")
                self.assertNotContains(response, ">MEOO</span>")
        self.assertContains(self.monitoring(segmento="ASSINATURA"), "ASSINATURA</span>")
        response = self.client.get(
            reverse("vehicles:export_csv"), {"segmento": "ASSINATURA"}
        )
        rows = list(csv.DictReader(StringIO(response.content.decode("utf-8-sig"))))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["Segmento"], "ASSINATURA")

    def test_history_and_snapshot_fields_display_subscription(self):
        today = timezone.localdate()
        for day in (today - timezone.timedelta(days=1), today):
            snapshot = DailySnapshot.objects.create(
                snapshot_date=day, segment="MEOO", stock=1
            )
            snapshot.items.create(
                plate=self.subscription.vehicle.plate,
                service_order=self.subscription.service_order,
                classification="present",
            )
            self.assertEqual(snapshot.get_segment_display(), "ASSINATURA")
        response = self.client.get("/", {"segmento": "ASSINATURA"})
        self.assertEqual(response.context["history_bases"][0]["segment"], "MEOO")
        self.assertEqual(response.context["history_bases"][0]["segment_label"], "ASSINATURA")
        self.assertContains(response, "ASSINATURA:")
        self.assertNotContains(response, "MEOO:")

    def test_segment_totals_keep_portfolio_and_current_base_boundaries(self):
        self.episode("FOR0001", self.supplier_b, segment="MEOO")
        absent = self.episode("AUS0001", self.supplier_a, segment="MEOO")
        absent.bi_present = False
        absent.save(update_fields=["bi_present"])
        self.client.force_login(self.owner)
        response = self.monitoring()
        self.assertEqual(response.context["filtered_plate_count"], 2)
        self.assertEqual(
            response.context["filtered_segment_counts"],
            {"RAC": 0, "GF": 1, "ASSINATURA": 1},
        )
        denied = self.monitoring(fornecedor=self.supplier_b.tax_id)
        self.assertEqual(denied.context["filtered_plate_count"], 0)
        self.assertEqual(
            denied.context["filtered_segment_counts"],
            {"RAC": 0, "GF": 0, "ASSINATURA": 0},
        )

    def test_import_preview_and_confirmation_accept_subscription_aliases(self):
        for index, label in enumerate(("MEOO", "MEO", "ASSINATURA", "assinatura")):
            with self.subTest(label=label):
                plate = "IMP" + str(index).zfill(4)
                job = self.upload([self.row(plate, "IMPORT-" + str(index), kind=label)])
                data = preview(job)
                self.assertEqual(data["rows"][0]["segment"], "MEOO")
                self.assertEqual(data["rows"][0]["segment_label"], "ASSINATURA")
                self.confirm(job)
                episode = Episode.objects.get(vehicle__plate=plate)
                self.assertEqual(episode.vehicle.segment, "MEOO")
                response = self.monitoring(segmento="ASSINATURA")
                self.assertEqual(response.context["filtered_plate_count"], 1)
                self.assertEqual(response.context["filtered_segment_counts"]["ASSINATURA"], 1)

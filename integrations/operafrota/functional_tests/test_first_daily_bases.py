from datetime import datetime, timedelta
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from imports_app.first_bases import refresh_first_daily_bases
from imports_app.models import ImportJob
from tracking.models import (
    DailySnapshot,
    DailySnapshotItem,
    FirstDailySnapshot,
    Episode,
)
from . import test_monitoring_import_sync as fixtures


class FirstDailyBaseTests(TestCase):
    row = fixtures.MonitoringImportSyncTests.row
    upload = fixtures.MonitoringImportSyncTests.upload

    def setUp(self):
        fixtures.MonitoringImportSyncTests.setUp(self)

    def confirm_at(self, job, moment):
        moment = datetime.fromisoformat(moment)
        with patch("imports_app.services.timezone.now", return_value=moment):
            fixtures.MonitoringImportSyncTests.confirm(self, job)
        return job

    def source(self, moment, plates, segment="GF", **changes):
        rows = [
            self.row(plate, "SS-" + plate, kind=segment, **changes) for plate in plates
        ]
        return self.confirm_at(self.upload(rows, segment=segment), moment)

    def report(self, **values):
        params = {"semana": "2026-12-14", "mes": "2026-12", "segmento": "GF", **values}
        response = self.client.get(reverse("suppliers:evolution"), params)
        self.assertEqual(response.status_code, 200)
        return response

    def setup_two_days(self):
        previous = self.source("2026-12-20T08:00:00-03:00", ["GFA1A11"])
        later_previous = self.source(
            "2026-12-20T16:00:00-03:00", ["GFB1A11", "GFC1A11"]
        )
        current = self.source("2026-12-21T08:00:00-03:00", ["GFA1A11", "GFC1A11"])
        later_current = self.source("2026-12-21T16:00:00-03:00", ["GFB1A11"])
        return previous, later_previous, current, later_current

    def test_first_files_are_preserved_while_latest_stock_keeps_updating(self):
        previous, _, current, _ = self.setup_two_days()
        first = {
            base.snapshot_date.day: base for base in FirstDailySnapshot.objects.all()
        }
        self.assertEqual(first[20].source_id, previous.pk)
        self.assertEqual(first[21].source_id, current.pk)
        self.assertEqual(
            set(first[20].items.values_list("plate", flat=True)), {"GFA1A11"}
        )
        self.assertEqual(
            set(first[21].items.values_list("plate", flat=True)), {"GFA1A11", "GFC1A11"}
        )
        self.assertEqual(
            dict(DailySnapshot.objects.values_list("snapshot_date__day", "stock")),
            {20: 2, 21: 1},
        )
        day = self.report().context["week"]["days"][-1]
        self.assertEqual((day["added"], day["removed"]), (1, 0))
        self.assertEqual(day["baseline"].day, 20)

    def test_rac_and_gf_each_use_their_own_first_file_for_the_two_dates(self):
        self.setup_two_days()
        first_rac = self.source("2026-12-20T09:00:00-03:00", ["RAA1A11"], segment="RAC")
        self.source("2026-12-20T17:00:00-03:00", ["RAB1A11"], segment="RAC")
        current_rac = self.source(
            "2026-12-21T09:00:00-03:00", ["RAA1A11", "RAC1A11"], segment="RAC"
        )
        self.source("2026-12-21T17:00:00-03:00", ["RAB1A11"], segment="RAC")
        day = self.report(segmento=["GF", "RAC"]).context["week"]["days"][-1]
        self.assertEqual((day["added"], day["removed"]), (2, 0))
        self.assertEqual(
            list(
                FirstDailySnapshot.objects.filter(segment="RAC")
                .order_by("snapshot_date")
                .values_list("source_id", flat=True)
            ),
            [first_rac.pk, current_rac.pk],
        )

    def test_preview_cancelled_and_error_jobs_do_not_choose_the_first_file(self):
        preview = self.upload([self.row("PRV1A11", "SS-PREVIEW")])
        for state in (ImportJob.State.CANCELLED, ImportJob.State.ERROR):
            ImportJob.objects.create(
                user=self.admin,
                segment="GF",
                state=state,
                original_name="fixture.xlsx",
                stored_file="fixture.xlsx",
                confirmed_at=datetime.fromisoformat("2026-12-21T07:00:00-03:00"),
            )
        self.assertFalse(FirstDailySnapshot.objects.exists())
        first = self.source("2026-12-21T08:00:00-03:00", ["GFA1A11"])
        self.assertEqual(FirstDailySnapshot.objects.get().source_id, first.pk)
        preview.refresh_from_db()
        self.assertEqual(preview.state, ImportJob.State.PREVIEW)

    def test_subscription_comes_from_the_same_first_gf_file(self):
        rows = [
            self.row("GFA1A11", "SS-GF"),
            self.row("ASG1A11", "SS-AS", kind="ASSINATURA"),
        ]
        first = self.confirm_at(self.upload(rows), "2026-12-21T08:00:00-03:00")
        self.source("2026-12-21T16:00:00-03:00", ["GFB1A11"])
        self.assertEqual(
            set(FirstDailySnapshot.objects.values_list("segment", "source_id")),
            {("GF", first.pk), ("MEOO", first.pk)},
        )
        self.assertEqual(
            FirstDailySnapshot.objects.get(segment="MEOO").items.get().plate, "ASG1A11"
        )

    def test_later_mixed_gf_file_does_not_replace_an_earlier_gf_only_file(self):
        first = self.source("2026-12-21T08:00:00-03:00", ["GFA1A11"])
        rows = [
            self.row("GFB1A11", "SS-GF"),
            self.row("ASG1A11", "SS-AS", kind="ASSINATURA"),
        ]
        self.confirm_at(self.upload(rows), "2026-12-21T16:00:00-03:00")
        self.assertEqual(FirstDailySnapshot.objects.get().source_id, first.pk)
        self.assertTrue(DailySnapshot.objects.filter(segment="MEOO", stock=1).exists())
        self.assertFalse(
            self.report(segmento="ASSINATURA").context["week"]["days"][-1]["available"]
        )

    def test_same_timestamp_uses_lowest_confirmed_job_id(self):
        first = self.source("2026-12-21T08:00:00-03:00", ["GFA1A11"])
        self.source("2026-12-21T08:00:00-03:00", ["GFB1A11"])
        self.assertEqual(FirstDailySnapshot.objects.get().source_id, first.pk)

    def test_first_gf_with_only_subscription_rows_keeps_a_complete_real_zero_for_gf(
        self,
    ):
        for day in (20, 21):
            rows = [self.row("ASG1A11", "SS-AS", kind="ASSINATURA")]
            self.confirm_at(self.upload(rows), f"2026-12-{day}T08:00:00-03:00")
        self.assertEqual(
            list(
                FirstDailySnapshot.objects.filter(segment="GF").values_list(
                    "stock", "attribution_captured"
                )
            ),
            [(0, True), (0, True)],
        )
        day = self.report().context["week"]["days"][-1]
        self.assertTrue(day["available"])
        self.assertEqual((day["added"], day["removed"]), (0, 0))

    def test_day_boundaries_use_the_system_timezone_not_the_utc_date(self):
        self.source("2026-12-21T02:55:00+00:00", ["GFA1A11"])
        self.source("2026-12-21T03:05:00+00:00", ["GFB1A11"])
        self.assertEqual(
            list(
                FirstDailySnapshot.objects.values_list("snapshot_date__day", flat=True)
            ),
            [20, 21],
        )
        day = self.report().context["week"]["days"][-1]
        self.assertEqual((day["added"], day["removed"]), (1, 1))

    def test_archived_first_files_are_recovered_without_touching_current_or_latest_data(
        self,
    ):
        previous, _, current, _ = self.setup_two_days()
        FirstDailySnapshot.objects.all().delete()
        before = (
            list(Episode.objects.order_by("pk").values()),
            list(DailySnapshot.objects.order_by("pk").values()),
            list(DailySnapshotItem.objects.order_by("pk").values()),
            list(ImportJob.objects.order_by("pk").values()),
        )
        result = refresh_first_daily_bases()
        self.assertEqual(result, {"saved": 2, "unavailable": 0})
        self.assertEqual(
            list(FirstDailySnapshot.objects.values_list("source_id", flat=True)),
            [previous.pk, current.pk],
        )
        after = (
            list(Episode.objects.order_by("pk").values()),
            list(DailySnapshot.objects.order_by("pk").values()),
            list(DailySnapshotItem.objects.order_by("pk").values()),
            list(ImportJob.objects.order_by("pk").values()),
        )
        self.assertEqual(before, after)
        with patch(
            "imports_app.recovery.read_confirmed_job",
            side_effect=AssertionError("A primeira base completa já está salva"),
        ):
            self.assertEqual(
                refresh_first_daily_bases(), {"saved": 0, "unavailable": 0}
            )

    def test_missing_first_file_is_not_replaced_by_a_later_file_or_latest_snapshot(
        self,
    ):
        previous, _, _, _ = self.setup_two_days()
        FirstDailySnapshot.objects.all().delete()
        previous.stored_file.delete(save=False)
        result = refresh_first_daily_bases()
        self.assertEqual(result["unavailable"], 1)
        base = FirstDailySnapshot.objects.get(snapshot_date__day=20)
        self.assertEqual(base.source_id, previous.pk)
        self.assertFalse(base.attribution_captured)
        self.assertFalse(self.report().context["week"]["days"][-1]["available"])

    def test_a_first_source_with_different_stock_is_unavailable(self):
        previous, later, _, _ = self.setup_two_days()
        FirstDailySnapshot.objects.all().delete()
        original_name = previous.stored_file.name
        storage = previous.stored_file.storage
        self.addCleanup(storage.delete, original_name)
        previous.stored_file.name = later.stored_file.name
        previous.save(update_fields=["stored_file"])
        self.assertEqual(refresh_first_daily_bases()["unavailable"], 1)
        self.assertFalse(
            FirstDailySnapshot.objects.get(snapshot_date__day=20).attribution_captured
        )

    def test_report_uses_frozen_data_even_if_original_files_are_no_longer_present(self):
        self.setup_two_days()
        for job in ImportJob.objects.all():
            job.stored_file.delete(save=False)
        before = list(FirstDailySnapshot.objects.values())
        day = self.report().context["week"]["days"][-1]
        self.assertEqual((day["added"], day["removed"]), (1, 0))
        self.assertEqual(list(FirstDailySnapshot.objects.values()), before)

    def test_missing_next_day_does_not_compare_with_a_later_day(self):
        self.source("2026-12-20T08:00:00-03:00", ["GFA1A11"])
        self.source("2026-12-22T08:00:00-03:00", ["GFB1A11"])
        day = self.report().context["week"]["days"][-1]
        self.assertFalse(day["available"])
        self.assertIsNone(day["baseline"])
        self.assertIn("dia seguinte", day["reason"])

    def test_page_explains_first_files_and_repeated_upload_policy(self):
        response = self.report()
        self.assertContains(response, "Primeiros anexos de cada dia")
        self.assertContains(response, "primeiro arquivo RAC")
        self.assertContains(response, "primeiro arquivo GF")
        self.assertContains(response, "Envios posteriores no mesmo dia")
        self.assertContains(response, "dois dias consecutivos")

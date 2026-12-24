from datetime import UTC, timedelta

from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from imports_app.context_processors import bi_import_status
from imports_app.models import ImportJob
from . import test_monitoring_import_sync as imports
from . import test_technician_filters as fixtures


class BIImportHeaderTests(TestCase):
    supplier = fixtures.TechnicianFilterTests.supplier
    episode = fixtures.TechnicianFilterTests.episode
    row = imports.MonitoringImportSyncTests.row
    upload = imports.MonitoringImportSyncTests.upload
    confirm = imports.MonitoringImportSyncTests.confirm

    def setUp(self):
        fixtures.TechnicianFilterTests.setUp(self)

    def job(self, when, segment="GF", state=ImportJob.State.DONE):
        return ImportJob.objects.create(
            user=self.admin,
            segment=segment,
            original_name="base-bi-sintetica.xlsx",
            stored_file="imports/base-bi-sintetica.xlsx",
            state=state,
            confirmed_at=when,
        )

    def monitoring(self):
        response = self.client.get(reverse("vehicles:list"))
        self.assertEqual(response.status_code, 200)
        return response

    def test_no_confirmed_import_does_not_invent_a_date(self):
        self.job(None)
        self.job(timezone.now(), state=ImportJob.State.PREVIEW)
        response = self.monitoring()
        self.assertIsNone(response.context["last_bi_import_at"])
        self.assertContains(response, "Base BI: nenhuma importação confirmada")

    def test_latest_confirmation_from_gf_or_rac_wins_over_newer_nonconfirmed_jobs(self):
        past = timezone.now() - timedelta(hours=2)
        self.job(past)
        latest = self.job(past + timedelta(minutes=20), segment="RAC")
        for state in (
            ImportJob.State.PREVIEW,
            ImportJob.State.CANCELLED,
            ImportJob.State.ERROR,
        ):
            self.job(past + timedelta(minutes=40), state=state)
        self.job(None)
        self.job(past - timedelta(days=1))
        response = self.monitoring()
        self.assertEqual(response.context["last_bi_import_at"], latest.confirmed_at)
        self.assertContains(
            response,
            timezone.localtime(latest.confirmed_at).strftime("%d/%m/%Y - %H:%M"),
        )

    def test_real_upload_preview_keeps_old_date_and_confirmation_refreshes_header(self):
        previous = self.job(timezone.now() - timedelta(hours=2))
        upload = self.upload([self.row("BIO0001", "SS-BI-DATA")])
        self.assertEqual(
            self.monitoring().context["last_bi_import_at"], previous.confirmed_at
        )
        self.confirm(upload)
        self.assertEqual(
            self.monitoring().context["last_bi_import_at"], upload.confirmed_at
        )
        self.assertGreater(upload.confirmed_at, previous.confirmed_at)

    def test_common_header_uses_the_same_date_on_operation_pages(self):
        latest = self.job(timezone.now() - timedelta(minutes=1))
        for route in (
            "dashboard",
            "vehicles:list",
            "vehicles:deliveries",
            "suppliers:list",
            "operations:admin_center",
        ):
            with self.subTest(route=route):
                response = self.client.get(reverse(route))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    response.context["last_bi_import_at"], latest.confirmed_at
                )
                self.assertContains(response, "data-bi-import-status")

    def test_local_date_format_keeps_the_correct_day_across_midnight_utc(self):
        when = (
            (timezone.now() - timedelta(days=1))
            .astimezone(UTC)
            .replace(hour=1, minute=5, second=0, microsecond=0)
        )
        self.job(when)
        with timezone.override("America/Sao_Paulo"):
            local = timezone.localtime(when)
            response = self.monitoring()
            self.assertContains(response, local.strftime("%d/%m/%Y - %H:%M"))
            self.assertContains(response, f'datetime="{local.isoformat()}"')

    def test_anonymous_context_does_not_query_imports(self):
        request = RequestFactory().get("/")
        request.user = AnonymousUser()
        with self.assertNumQueries(0):
            self.assertEqual(bi_import_status(request), {})

from datetime import datetime, timedelta, timezone as dt_timezone
from unittest.mock import patch
from urllib.parse import urlencode

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from corporate_access.models import CorporateIdentity
from imports_app.models import ImportJob
from tracking.deliveries import confirm_delivery, with_delivery_flags
from tracking.models import DeliveryConfirmation, Episode, Stage, Status, Update
from tracking.services import register_update
from . import test_monitoring_import_sync as fixtures


class DeliveryConfirmationTests(TestCase):
    row = fixtures.MonitoringImportSyncTests.row
    upload = fixtures.MonitoringImportSyncTests.upload
    confirm_import = fixtures.MonitoringImportSyncTests.confirm

    def setUp(self):
        self.enterContext(timezone.override("America/Sao_Paulo"))
        self.now = datetime(2026, 12, 21, 14, tzinfo=dt_timezone.utc)
        self.clock = self.enterContext(patch("django.utils.timezone.now", return_value=self.now))
        fixtures.MonitoringImportSyncTests.setUp(self)
        self.import_rows([self.row("GFA1A11", "SS-1")], "2026-12-21T08:00:00-03:00")
        self.clock.return_value = self.now
        self.episode = Episode.objects.get()

    def import_rows(self, rows, moment, segment="GF"):
        self.clock.return_value = datetime.fromisoformat(moment)
        self.client.force_login(self.admin)
        job = self.upload(rows, segment)
        self.confirm_import(job)
        return job

    def record(self, episode=None, **values):
        return confirm_delivery(
            episode=episode or self.episode,
            user=self.admin,
            comment="Confirmação sintética.",
            **values,
        )

    def active_alert(self, episode=None):
        return with_delivery_flags(Episode.objects.all()).get(
            pk=(episode or self.episode).pk
        ).delivery_prorrogated

    def next_day(self, rows=None, moment="2026-12-22T08:00:00-03:00", segment="GF"):
        return self.import_rows(
            rows or [self.row("GFA1A11", "SS-1")], moment, segment
        )

    def test_confirmation_creates_audited_history_once_and_keeps_monitoring_open(self):
        update, created = self.record()
        self.assertTrue(created)
        record = DeliveryConfirmation.objects.get()
        self.assertEqual(record.confirmed_update, update)
        self.assertEqual(record.confirmed_update.author, self.admin)
        self.assertEqual(record.confirmed_date.isoformat(), "2026-12-21")
        self.assertEqual((record.plate, record.service_order, record.segment), ("GFA1A11", "SS-1", "GF"))
        self.assertIsNone(record.checked_import_id)
        self.assertFalse(self.active_alert())
        same, created = self.record()
        self.assertFalse(created)
        self.assertEqual(same.pk, update.pk)
        self.assertEqual(DeliveryConfirmation.objects.count(), 1)
        self.assertEqual(Update.objects.count(), 1)
        self.episode.refresh_from_db()
        self.assertTrue(self.episode.bi_present)
        self.assertIsNone(self.episode.closed_at)

    def test_button_records_delivery_without_requiring_a_comment_and_preserves_return(self):
        origin = reverse("vehicles:list") + "?fornecedor=" + self.episode.supplier.tax_id
        url = reverse("tracking:quick_update", args=[self.episode.pk]) + "?" + urlencode({"return_to": origin})
        response = self.client.post(url, {"confirm_delivery": "1", "return_to": origin})
        self.assertEqual(response.status_code, 302)
        self.assertIn("return_to=", response.url)
        record = DeliveryConfirmation.objects.get()
        self.assertEqual(record.confirmed_update.comment, "Entrega confirmada.")
        history = self.client.get(response.url)
        self.assertContains(history, "Entrega confirmada")
        form = self.client.get(url)
        self.assertContains(form, "Entrega confirmada hoje")
        duplicate = self.client.post(url, {"confirm_delivery": "1", "return_to": origin})
        self.assertEqual(duplicate.status_code, 302)
        self.assertEqual(Update.objects.count(), 1)

    def test_confirmation_saves_the_entered_status_contact_and_comment(self):
        stage = Stage.objects.create(name="Finalização sintética")
        status = Status.objects.create(name="Pronto sintético", stage=stage)
        response = self.client.post(
            reverse("tracking:quick_update", args=[self.episode.pk]),
            {
                "confirm_delivery": "1", "comment": "Contato para retirada.",
                "status": status.pk, "contact_name": "Contato sintético",
                "contact_phone": "000000000", "mobile": "1",
            },
        )
        self.assertEqual(response.status_code, 302)
        record = DeliveryConfirmation.objects.get()
        self.assertEqual(record.confirmed_status, status)
        self.assertIsNone(record.resolved_at)
        self.assertEqual(record.confirmed_update.comment, "Contato para retirada.")
        self.assertEqual(record.confirmed_update.contact_name, "Contato sintético")
        self.assertEqual(record.confirmed_update.origin, "mobile")

    def test_invalid_form_does_not_confirm_and_regular_update_still_requires_comment(self):
        url = reverse("tracking:quick_update", args=[self.episode.pk])
        response = self.client.post(url, {"confirm_delivery": "1", "expected_at": "inválido"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(DeliveryConfirmation.objects.exists())
        response = self.client.post(url, {"comment": ""})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Update.objects.exists())

    def test_confirmation_is_bound_to_server_local_day_and_has_database_uniqueness(self):
        self.clock.return_value = datetime(2026, 12, 22, 2, 30, tzinfo=dt_timezone.utc)
        self.record()
        record = DeliveryConfirmation.objects.get()
        self.assertEqual(record.confirmed_date.isoformat(), "2026-12-21")
        with self.assertRaises(IntegrityError), transaction.atomic():
            DeliveryConfirmation.objects.create(
                episode=self.episode, confirmed_date=record.confirmed_date,
                plate=record.plate, service_order=record.service_order,
                segment="GF", confirmed_status=self.episode.status,
            )

    def test_only_confirmed_deliveries_count_independently_of_forecast(self):
        self.episode.expected_at = self.now + timedelta(days=5)
        self.episode.save()
        empty = self.client.get(reverse("vehicles:deliveries"))
        self.assertEqual(empty.context["delivery_counts"]["total"], 0)
        self.record()
        response = self.client.get(reverse("vehicles:deliveries"))
        self.assertEqual(response.context["delivery_counts"]["total"], 1)
        self.assertContains(response, "Entrega confirmada hoje")
        self.assertContains(response, 'data-delivery-count="GF">1</b>')
        self.assertEqual(list(response.context["page"])[0].pk, self.episode.pk)

    def test_get_csrf_permissions_and_closed_records_cannot_confirm(self):
        url = reverse("tracking:quick_update", args=[self.episode.pk])
        self.assertEqual(self.client.get(url, {"confirm_delivery": "1"}).status_code, 200)
        self.assertFalse(DeliveryConfirmation.objects.exists())
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.admin)
        self.assertEqual(csrf.post(url, {"confirm_delivery": "1"}).status_code, 403)
        user = get_user_model().objects.create_user("delivery_none", email="none.fixture@localiza.com")
        CorporateIdentity.objects.create(user=user, email=user.email, verified_at=self.now)
        self.client.force_login(user)
        self.assertEqual(self.client.post(url, {"confirm_delivery": "1"}).status_code, 403)
        self.client.force_login(self.admin)
        self.episode.closed_at = self.now
        self.episode.save()
        self.assertEqual(self.client.post(url, {"confirm_delivery": "1"}).status_code, 404)
        self.assertFalse(DeliveryConfirmation.objects.exists())

    def test_same_day_import_never_marks_the_confirmation_as_prorrogated(self):
        self.record()
        self.next_day(moment="2026-12-21T16:00:00-03:00")
        self.assertFalse(self.active_alert())
        self.assertFalse(Update.objects.filter(origin=Update.Origin.IMPORT).exists())

    def test_first_next_day_import_marks_same_plate_and_ss_once_without_human_update(self):
        self.record()
        self.episode.refresh_from_db()
        last_human_update = self.episode.last_update_at
        job = self.next_day()
        record = DeliveryConfirmation.objects.get()
        self.assertEqual(record.checked_import, job)
        self.assertIsNotNone(record.prorrogated_at)
        self.assertTrue(self.active_alert())
        automatic = Update.objects.get(origin=Update.Origin.IMPORT)
        self.assertIn("Prorrogada", automatic.comment)
        self.assertIn("Atenção à tratativa", automatic.comment)
        self.assertEqual(automatic.episode, self.episode)
        self.episode.refresh_from_db()
        self.assertEqual(self.episode.last_update_at, last_human_update)
        self.next_day(moment="2026-12-22T16:00:00-03:00")
        self.assertEqual(Update.objects.filter(origin=Update.Origin.IMPORT).count(), 1)
        response = self.client.get(reverse("vehicles:list"))
        self.assertContains(response, "Prorrogado")
        self.assertContains(response, "data-delivery-prorrogated")

    def test_new_ss_for_the_same_plate_does_not_receive_the_old_confirmation_alert(self):
        self.record()
        self.next_day([self.row("GFA1A11", "SS-2")])
        self.assertFalse(self.active_alert())
        new = Episode.objects.get(service_order="SS-2")
        self.assertFalse(self.active_alert(new))
        self.assertFalse(Update.objects.filter(origin=Update.Origin.IMPORT).exists())

    def test_later_import_cannot_replace_the_first_next_day_result(self):
        self.record()
        self.next_day([self.row("OUT1A11", "SS-OUTRA")])
        self.next_day(moment="2026-12-22T16:00:00-03:00")
        record = DeliveryConfirmation.objects.get()
        self.assertIsNotNone(record.resolved_at)
        self.assertFalse(self.active_alert())
        self.assertFalse(Update.objects.filter(origin=Update.Origin.IMPORT).exists())

    def test_status_changed_on_import_disarms_the_confirmation(self):
        self.record()
        row = self.row("GFA1A11", "SS-1")
        row[3] = "PEÇAS SINTÉTICO"
        self.next_day([row])
        record = DeliveryConfirmation.objects.get()
        self.assertIsNotNone(record.resolved_at)
        self.assertFalse(self.active_alert())
        self.assertFalse(Update.objects.filter(origin=Update.Origin.IMPORT).exists())

    def test_status_change_clears_alert_and_keeps_the_prorrogation_in_history(self):
        self.record()
        self.next_day()
        self.assertTrue(self.active_alert())
        self.episode.refresh_from_db()
        stage = Stage.objects.create(name="Nova etapa sintética")
        status = Status.objects.create(name="Novo status sintético", stage=stage)
        register_update(episode=self.episode, user=self.admin, comment="Tratativa atualizada.", status=status)
        self.assertFalse(self.active_alert())
        response = self.client.get(reverse("tracking:detail", args=[self.episode.pk]))
        self.assertContains(response, "Prorrogada")
        self.assertNotContains(response, "data-delivery-prorrogated")
        old = Status.objects.get(name="EM SERVICO")
        self.episode.status = old
        self.episode.save()
        self.assertFalse(self.active_alert())

    def test_comment_and_forecast_change_without_status_change_keep_the_alert(self):
        self.record()
        self.next_day()
        self.episode.refresh_from_db()
        register_update(
            episode=self.episode, user=self.admin, comment="Nova ligação.",
            expected_marker=True, expected=self.now + timedelta(days=5),
        )
        self.assertTrue(self.active_alert())

    def test_direct_status_save_also_clears_the_alert(self):
        self.record()
        self.next_day()
        self.episode.refresh_from_db()
        self.episode.status = Status.objects.create(name="Novo status direto", stage=self.episode.stage)
        self.episode.save(update_fields=["status"])
        self.assertFalse(self.active_alert())

    def test_other_segment_import_does_not_check_the_confirmation(self):
        self.record()
        self.next_day(
            [self.row("RAC1A11", "SS-RAC", kind="RAC")],
            segment="RAC",
        )
        self.assertFalse(self.active_alert())
        self.assertIsNone(DeliveryConfirmation.objects.get().checked_import_id)
        self.next_day(moment="2026-12-22T10:00:00-03:00")
        self.assertTrue(self.active_alert())

    def test_a_preview_does_not_trigger_or_replace_the_first_confirmed_import(self):
        self.record()
        self.clock.return_value = datetime.fromisoformat("2026-12-22T07:00:00-03:00")
        self.client.force_login(self.admin)
        self.upload([self.row("GFA1A11", "SS-1")])
        self.assertFalse(self.active_alert())
        self.next_day()
        self.assertTrue(self.active_alert())

    def test_rac_and_subscription_are_checked_by_their_first_applicable_family(self):
        gf = self.row("GFA1A11", "SS-1")
        subscription = self.row("ASG1A11", "SS-AS", kind="ASSINATURA")
        rac = self.row("RAC1A11", "SS-RAC", kind="RAC")
        self.import_rows([gf, subscription], "2026-12-21T09:00:00-03:00")
        self.import_rows([rac], "2026-12-21T09:00:00-03:00", "RAC")
        self.clock.return_value = self.now
        as_episode = Episode.objects.get(service_order="SS-AS")
        rac_episode = Episode.objects.get(service_order="SS-RAC")
        self.record(as_episode)
        self.record(rac_episode)
        self.import_rows([rac], "2026-12-22T07:00:00-03:00", "RAC")
        self.assertTrue(self.active_alert(rac_episode))
        self.assertFalse(self.active_alert(as_episode))
        self.import_rows([gf, subscription], "2026-12-22T08:00:00-03:00")
        self.assertTrue(self.active_alert(as_episode))
        self.assertEqual(Update.objects.filter(origin=Update.Origin.IMPORT).count(), 2)

    def test_update_only_user_can_confirm_own_plate_without_reassigning_or_accessing_others(self):
        self.import_rows(
            [self.row("GFA1A11", "SS-1"), self.row("PRV1A11", "SS-PRIVADA", supplier="2")],
            "2026-12-21T09:00:00-03:00",
        )
        owner = get_user_model().objects.create_user("delivery_owner", email="owner.fixture@localiza.com")
        CorporateIdentity.objects.create(user=owner, email=owner.email, verified_at=self.now)
        owner.user_permissions.add(*Permission.objects.filter(codename__in=["view_episode", "add_update"]))
        self.episode.refresh_from_db()
        self.episode.supplier.owner = owner
        self.episode.supplier.save()
        self.client.force_login(owner)
        response = self.client.post(
            reverse("tracking:quick_update", args=[self.episode.pk]),
            {"confirm_delivery": "1", "assigned_to": self.admin.pk},
        )
        self.assertEqual(response.status_code, 302)
        self.episode.refresh_from_db()
        self.assertIsNone(self.episode.assigned_to_id)
        private = Episode.objects.get(service_order="SS-PRIVADA")
        response = self.client.post(
            reverse("tracking:quick_update", args=[private.pk]),
            {"confirm_delivery": "1"},
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(DeliveryConfirmation.objects.count(), 1)

    def test_missing_next_day_import_does_not_invent_a_prorrogation_for_an_older_day(self):
        self.record()
        self.next_day(moment="2026-12-23T08:00:00-03:00")
        self.assertFalse(self.active_alert())
        self.assertFalse(Update.objects.filter(origin=Update.Origin.IMPORT).exists())

from datetime import datetime
from unittest.mock import patch

from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from audits.models import AuditEvent
from imports_app.first_bases import refresh_first_daily_bases
from imports_app.invalidation import invalidate_imports
from imports_app.models import ImportJob
from imports_app.services import confirm
from tracking.deliveries import confirm_delivery, with_delivery_flags
from tracking.models import (
    DailySnapshot,
    DeliveryConfirmation,
    Episode,
    FirstDailySnapshot,
    Update,
)
from tracking.services import register_update
from vehicles.models import Supplier, Vehicle
from . import test_monitoring_import_sync as fixtures


class ImportInvalidationTests(TestCase):
    row = fixtures.MonitoringImportSyncTests.row
    upload = fixtures.MonitoringImportSyncTests.upload
    confirm = fixtures.MonitoringImportSyncTests.confirm
    monitoring = fixtures.MonitoringImportSyncTests.monitoring
    keys = fixtures.MonitoringImportSyncTests.keys

    def setUp(self):
        self.enterContext(timezone.override("America/Sao_Paulo"))
        self.clock = self.enterContext(
            patch(
                "django.utils.timezone.now",
                return_value=datetime.fromisoformat("2026-12-26T12:00:00-03:00"),
            )
        )
        fixtures.MonitoringImportSyncTests.setUp(self)

    def source(
        self,
        day,
        plates,
        *,
        segment="GF",
        hour="08:00",
        name="fixture.xlsx",
        kinds=None,
    ):
        rows = [
            self.row(plate, "SS-" + plate, kind=(kinds or {}).get(plate, segment))
            for plate in plates
        ]
        job = self.upload(rows, segment)
        job.original_name = name
        job.save(update_fields=["original_name"])
        with patch(
            "django.utils.timezone.now",
            return_value=datetime.fromisoformat(f"2026-12-{day}T{hour}:00-03:00"),
        ):
            self.confirm(job)
        return job

    def withdraw(self, *jobs):
        return invalidate_imports(
            [job.pk for job in jobs],
            actor=self.admin,
            reason="Anexo enviado incorretamente; será substituído.",
        )

    def test_withdraw_two_families_then_new_uploads_supply_the_first_valid_bases(self):
        self.source(20, ["GFA1A11"])
        self.source(20, ["RAA1A11"], segment="RAC")
        bad_gf = self.source(21, ["BAD1A11"], name="data (48).xlsx")
        bad_rac = self.source(21, ["BAD2A22"], segment="RAC", name="data (49).xlsx")
        episode = Episode.objects.get(vehicle__plate="BAD1A11")
        update = register_update(
            episode=episode, user=self.admin, comment="Contato manual preservado"
        )
        counts = (
            Episode.objects.count(),
            Vehicle.objects.count(),
            Supplier.all_objects.count(),
        )
        result = self.withdraw(bad_gf, bad_rac)
        self.assertEqual((result["invalidated"], result["hidden_episodes"]), (2, 2))
        self.assertFalse(
            FirstDailySnapshot.objects.filter(snapshot_date="2026-12-21").exists()
        )
        self.assertFalse(
            DailySnapshot.objects.filter(snapshot_date="2026-12-21").exists()
        )
        self.assertEqual(self.keys(self.monitoring()), set())
        self.assertEqual(
            counts,
            (
                Episode.objects.count(),
                Vehicle.objects.count(),
                Supplier.all_objects.count(),
            ),
        )
        self.assertTrue(
            Update.objects.filter(
                pk=update.pk, comment="Contato manual preservado"
            ).exists()
        )
        for job in (bad_gf, bad_rac):
            job.refresh_from_db()
            self.assertEqual(job.state, ImportJob.State.INVALIDATED)
            self.assertEqual(job.invalidated_by_id, self.admin.pk)
            self.assertTrue(job.stored_file.storage.exists(job.stored_file.name))
        gf = self.source(21, ["GFC1A11"], hour="13:00", name="data (48).xlsx")
        rac = self.source(21, ["RAC1A11"], segment="RAC", hour="13:05")
        self.assertEqual(
            set(
                FirstDailySnapshot.objects.filter(
                    snapshot_date="2026-12-21"
                ).values_list("source_id", flat=True)
            ),
            {gf.pk, rac.pk},
        )
        self.assertEqual(
            self.keys(self.monitoring()),
            {("GFC1A11", "SS-GFC1A11"), ("RAC1A11", "SS-RAC1A11")},
        )
        report = self.client.get(
            reverse("suppliers:evolution"),
            {"semana": "2026-12-14", "mes": "2026-12", "segmento": "GF"},
        )
        self.assertEqual(
            (
                report.context["week"]["days"][-1]["added"],
                report.context["week"]["days"][-1]["removed"],
            ),
            (1, 1),
        )

    def test_later_valid_file_is_promoted_without_changing_its_current_rows(self):
        bad = self.source(21, ["BAD1A11"])
        good = self.source(21, ["GFA1A11", "GFB1A11"], hour="12:00")
        episode = Episode.objects.get(vehicle__plate="GFA1A11")
        register_update(
            episode=episode,
            user=self.admin,
            comment="Contato posterior",
            assignee_marker=True,
            assignee=self.admin,
        )
        episode.refresh_from_db()
        fields = (
            episode.status_id,
            episode.assigned_to_id,
            episode.last_update_at,
            episode.bi_last_sync,
        )
        self.withdraw(bad)
        self.assertEqual(FirstDailySnapshot.objects.get().source_id, good.pk)
        self.assertEqual(DailySnapshot.objects.get().stock, 2)
        episode.refresh_from_db()
        self.assertEqual(
            (
                episode.status_id,
                episode.assigned_to_id,
                episode.last_update_at,
                episode.bi_last_sync,
            ),
            fields,
        )
        self.assertTrue(episode.bi_present)
        self.assertEqual(len(self.keys(self.monitoring())), 2)

    def test_latest_bad_file_restores_earlier_daily_stock_without_overwriting_history(
        self,
    ):
        first = self.source(21, ["GFA1A11"])
        bad = self.source(21, ["BAD1A11", "BAD2A22"], hour="12:00")
        self.withdraw(bad)
        self.assertEqual(FirstDailySnapshot.objects.get().source_id, first.pk)
        self.assertEqual(
            list(DailySnapshot.objects.get().items.values_list("plate", flat=True)),
            ["GFA1A11"],
        )
        self.assertFalse(Episode.objects.get(vehicle__plate="GFA1A11").bi_present)
        self.source(21, ["GFA1A11"], hour="16:00")
        self.assertTrue(Episode.objects.get(vehicle__plate="GFA1A11").bi_present)

    def test_following_day_differences_no_longer_use_the_withdrawn_stock(self):
        self.source(20, ["GFA1A11"])
        bad = self.source(21, ["BAD1A11", "BAD2A22"])
        good = self.source(22, ["GFA1A11", "GFC1A11"])
        self.assertEqual(DailySnapshot.objects.get(snapshot_date="2026-12-22").exits, 2)
        self.withdraw(bad)
        base = DailySnapshot.objects.get(snapshot_date="2026-12-22")
        self.assertEqual(
            (base.stock, base.entries, base.exits, base.unchanged), (2, 1, 0, 1)
        )
        self.assertEqual(
            dict(base.items.values_list("plate", "classification")),
            {"GFA1A11": "present", "GFC1A11": "new"},
        )
        self.assertEqual(
            FirstDailySnapshot.objects.get(snapshot_date="2026-12-22").source_id,
            good.pk,
        )
        report = self.client.get(
            reverse("suppliers:evolution"),
            {"semana": "2026-12-21", "mes": "2026-12", "segmento": "GF"},
        )
        self.assertFalse(report.context["week"]["days"][0]["available"])
        before = report.context["month"]["days"][19]
        self.assertEqual(before["date"].isoformat(), "2026-12-20")
        self.assertFalse(before["available"])
        self.assertIn("dia seguinte", before["reason"])

    def test_mixed_gf_is_replaced_as_a_family_without_inventing_subscription(self):
        bad = self.source(21, ["GFA1A11", "ASG1A11"], kinds={"ASG1A11": "ASSINATURA"})
        self.withdraw(bad)
        self.assertFalse(DailySnapshot.objects.exists())
        good = self.source(21, ["GFB1A11"], hour="12:00")
        self.assertEqual(
            list(FirstDailySnapshot.objects.values_list("segment", "source_id")),
            [("GF", good.pk)],
        )
        self.assertFalse(DailySnapshot.objects.filter(segment="MEOO").exists())

    def test_invalidated_source_is_never_resurrected_by_recovery_or_repeat(self):
        bad = self.source(21, ["BAD1A11"])
        self.withdraw(bad)
        self.assertEqual(self.withdraw(bad)["invalidated"], 0)
        refresh_first_daily_bases()
        self.assertFalse(FirstDailySnapshot.objects.exists())
        with self.assertRaises(ValueError):
            confirm(bad, "Base", self.admin)
        self.assertEqual(
            AuditEvent.objects.filter(action="invalidate_import").count(), 1
        )

    def test_missing_retained_first_file_stays_unavailable_instead_of_using_a_later_one(
        self,
    ):
        bad = self.source(21, ["BAD1A11"])
        first_valid = self.source(21, ["GFA1A11"], hour="12:00")
        last_valid = self.source(21, ["GFB1A11"], hour="16:00")
        first_valid.stored_file.delete(save=False)
        result = self.withdraw(bad)
        base = FirstDailySnapshot.objects.get()
        self.assertEqual(base.source_id, first_valid.pk)
        self.assertFalse(base.attribution_captured)
        self.assertGreater(result["unavailable_bases"], 0)
        self.assertEqual(
            set(DailySnapshot.objects.get().items.values_list("plate", flat=True)),
            {"GFB1A11"},
        )
        self.assertEqual(
            Episode.objects.get(vehicle__plate="GFB1A11").bi_last_sync,
            last_valid.confirmed_at,
        )

    def test_withdrawing_a_delivery_check_removes_alert_but_preserves_confirmation(
        self,
    ):
        self.source(20, ["GFA1A11"])
        episode = Episode.objects.get()
        with patch(
            "django.utils.timezone.now",
            return_value=datetime.fromisoformat("2026-12-20T15:00:00-03:00"),
        ):
            confirmation, _ = confirm_delivery(
                episode=episode, user=self.admin, comment="Entrega confirmada"
            )
        bad = self.source(21, ["GFA1A11"])
        self.assertTrue(
            with_delivery_flags(Episode.objects.all()).get().delivery_prorrogated
        )
        self.withdraw(bad)
        delivery = DeliveryConfirmation.objects.get()
        self.assertEqual(delivery.confirmed_update_id, confirmation.pk)
        self.assertIsNone(delivery.checked_import_id)
        self.assertIsNone(delivery.prorrogated_at)
        self.assertFalse(
            with_delivery_flags(Episode.objects.all()).get().delivery_prorrogated
        )
        self.assertTrue(
            Update.objects.filter(changes__invalidated_import=bad.pk).exists()
        )
        good = self.source(21, ["GFA1A11"], hour="12:00")
        delivery.refresh_from_db()
        self.assertEqual(delivery.checked_import_id, good.pk)
        self.assertTrue(
            with_delivery_flags(Episode.objects.all()).get().delivery_prorrogated
        )

    def test_selection_is_atomic_and_rejects_preview_missing_ids_and_missing_reason(
        self,
    ):
        bad = self.source(21, ["BAD1A11"])
        preview = self.upload([self.row("GFA1A11", "SS-NEW")])
        for ids, reason in (
            ([bad.pk, preview.pk], "Erro"),
            ([bad.pk, 99999999], "Erro"),
            ([bad.pk], " "),
        ):
            with self.assertRaises(ValueError):
                invalidate_imports(ids, actor=self.admin, reason=reason)
            bad.refresh_from_db()
            self.assertEqual(bad.state, ImportJob.State.DONE)
            self.assertTrue(Episode.objects.get().bi_present)

    def test_history_requires_confirmed_administrator_and_csrf(self):
        job = self.source(21, ["BAD1A11"])
        url = reverse("imports_app:history")
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.admin)
        self.assertEqual(
            csrf_client.post(url, {"jobs": [job.pk], "reason": "Erro"}).status_code, 403
        )
        self.admin.is_superuser = False
        self.admin.save(update_fields=["is_superuser"])
        self.assertEqual(self.client.get(url).status_code, 302)
        with self.assertRaises(PermissionDenied):
            self.withdraw(job)
        self.admin.groups.add(Group.objects.get_or_create(name="ADMINISTRADOR")[0])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(
            self.client.get(url, {"jobs": job.pk, "reason": "Erro"}).status_code, 200
        )
        job.refresh_from_db()
        self.assertEqual(job.state, ImportJob.State.DONE)
        identity = self.admin.corporateidentity
        identity.verified_at = None
        identity.save(update_fields=["verified_at"])
        self.assertEqual(
            self.client.post(url, {"jobs": [job.pk], "reason": "Erro"}).status_code, 302
        )
        job.refresh_from_db()
        self.assertEqual(job.state, ImportJob.State.DONE)

    def test_history_search_batch_action_and_escaped_names(self):
        one = self.source(21, ["BAD1A11"], name="data (48).xlsx")
        two = self.source(21, ["BAD2A22"], segment="RAC", name="data (49).xlsx")
        url = reverse("imports_app:history")
        self.assertContains(
            self.client.get(reverse("imports_app:upload")), "Histórico de importações"
        )
        response = self.client.get(url, {"q": "data (48)"})
        self.assertEqual(list(response.context["page"]), [one])
        invalid = self.client.post(url, {"jobs": [one.pk], "reason": ""})
        self.assertEqual(invalid.status_code, 200)
        one.refresh_from_db()
        self.assertEqual(one.state, ImportJob.State.DONE)
        response = self.client.post(
            url,
            {"jobs": [one.pk, two.pk], "reason": "Anexo incorreto <script>"},
            follow=True,
        )
        self.assertContains(response, "2 importações desconsideradas")
        self.assertContains(response, "Anexo incorreto &lt;script&gt;")
        self.assertEqual(
            ImportJob.objects.filter(state=ImportJob.State.INVALIDATED).count(), 2
        )
        self.assertNotContains(response, 'name="jobs"')

    def test_timestamp_tie_keeps_a_later_valid_sync_but_hides_a_later_bad_sync(self):
        bad = self.source(21, ["GFA1A11"])
        self.source(21, ["GFA1A11"])
        self.withdraw(bad)
        self.assertTrue(Episode.objects.get().bi_present)
        later_bad = self.source(21, ["GFA1A11"])
        self.withdraw(later_bad)
        self.assertFalse(Episode.objects.get().bi_present)

    def test_gf_only_withdrawal_preserves_valid_subscription_and_rac_sources(self):
        mixed = self.source(21, ["GFA1A11", "ASG1A11"], kinds={"ASG1A11": "ASSINATURA"})
        rac = self.source(21, ["RAA1A11"], segment="RAC")
        bad = self.source(21, ["BAD1A11"], hour="12:00")
        self.withdraw(bad)
        self.assertTrue(DailySnapshot.objects.filter(segment="MEOO", stock=1).exists())
        self.assertTrue(DailySnapshot.objects.filter(segment="RAC", stock=1).exists())
        self.assertEqual(
            set(FirstDailySnapshot.objects.values_list("source_id", flat=True)),
            {mixed.pk, rac.pk},
        )
        self.assertTrue(Episode.objects.get(vehicle__plate="ASG1A11").bi_present)
        self.assertTrue(Episode.objects.get(vehicle__plate="RAA1A11").bi_present)

    def test_withdrawing_sequential_bad_files_never_restores_an_already_withdrawn_file(
        self,
    ):
        one = self.source(21, ["BAD1A11"])
        two = self.source(21, ["BAD2A22"], hour="12:00")
        self.withdraw(two)
        self.withdraw(one)
        self.assertFalse(DailySnapshot.objects.exists())
        self.assertFalse(FirstDailySnapshot.objects.exists())

    def test_database_failure_rolls_back_state_snapshots_and_visibility(self):
        job = self.source(21, ["BAD1A11"])
        with patch(
            "imports_app.invalidation.AuditEvent.log",
            side_effect=RuntimeError("Synthetic rollback"),
        ):
            with self.assertRaises(RuntimeError):
                self.withdraw(job)
        job.refresh_from_db()
        self.assertEqual(job.state, ImportJob.State.DONE)
        self.assertTrue(Episode.objects.get().bi_present)
        self.assertTrue(DailySnapshot.objects.exists())
        self.assertTrue(FirstDailySnapshot.objects.exists())

    def test_missing_bad_archive_does_not_prevent_withdrawal(self):
        job = self.source(21, ["BAD1A11"])
        job.stored_file.delete(save=False)
        self.assertEqual(self.withdraw(job)["invalidated"], 1)
        self.assertFalse(DailySnapshot.objects.exists())

    def test_local_day_is_used_at_the_utc_date_boundary(self):
        bad = self.source(21, ["BAD1A11"], hour="23:10")
        self.withdraw(bad)
        good = self.source(21, ["GFA1A11"], hour="23:30")
        self.assertEqual(
            FirstDailySnapshot.objects.get().snapshot_date.isoformat(), "2026-12-21"
        )
        self.assertEqual(FirstDailySnapshot.objects.get().source_id, good.pk)

    def test_replacement_with_only_subscription_keeps_a_real_empty_gf_base(self):
        bad = self.source(21, ["BAD1A11"])
        self.withdraw(bad)
        good = self.source(
            21, ["ASG1A11"], hour="12:00", kinds={"ASG1A11": "ASSINATURA"}
        )
        base = FirstDailySnapshot.objects.get(segment="GF")
        self.assertEqual(
            (base.source_id, base.stock, base.attribution_captured), (good.pk, 0, True)
        )
        self.assertEqual(DailySnapshot.objects.get(segment="GF").stock, 0)

    def test_legacy_valid_gf_only_file_does_not_replace_subscription(self):
        mixed = self.source(21, ["GFA1A11", "ASG1A11"], kinds={"ASG1A11": "ASSINATURA"})
        valid = self.source(21, ["GFB1A11"], hour="10:00")
        valid.summary.pop("segments")
        valid.save(update_fields=["summary"])
        bad = self.source(
            21, ["BAD1A11", "BAD2A22"], hour="12:00", kinds={"BAD2A22": "ASSINATURA"}
        )
        self.withdraw(bad)
        self.assertEqual(
            set(
                DailySnapshot.objects.get(segment="MEOO").items.values_list(
                    "plate", flat=True
                )
            ),
            {"ASG1A11"},
        )
        self.assertEqual(
            FirstDailySnapshot.objects.get(segment="MEOO").source_id, mixed.pk
        )

    def test_retained_file_with_incompatible_stock_is_not_used_for_recovery(self):
        valid = self.source(21, ["GFA1A11"])
        valid.summary["stock"] = 100
        valid.save(update_fields=["summary"])
        bad = self.source(21, ["BAD1A11"], hour="12:00")
        result = self.withdraw(bad)
        self.assertFalse(DailySnapshot.objects.exists())
        self.assertGreater(result["unavailable_bases"], 0)

    def test_recovery_reuses_the_masked_legacy_supplier_chosen_on_import(self):
        supplier = Supplier.objects.create(
            tax_id="11.111.111/1111-11",
            display_name="Fornecedor legado",
            legal_name="Fornecedor legado",
        )
        bad = self.source(21, ["BAD1A11"])
        good = self.source(21, ["GFA1A11"], hour="12:00")
        self.withdraw(bad)
        base = FirstDailySnapshot.objects.get()
        self.assertEqual(base.source_id, good.pk)
        self.assertTrue(base.attribution_captured)
        self.assertEqual(base.items.get().supplier_id, supplier.pk)

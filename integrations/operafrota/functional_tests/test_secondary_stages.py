from datetime import timedelta
from urllib.parse import urlencode

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from imports_app.recovery import refresh_saved_bases
from tracking.models import Episode, Stage, Status
from tracking.services import register_update
from . import test_monitoring_import_sync as imports
from . import test_technician_filters as fixtures
from . import test_vehicle_details as details


class SecondaryStageImportTests(TestCase):
    row = imports.MonitoringImportSyncTests.row
    upload = details.VehicleDetailsTests.upload
    confirm = imports.MonitoringImportSyncTests.confirm

    def setUp(self):
        imports.MonitoringImportSyncTests.setUp(self)

    def test_secondary_column_is_imported_for_rac_zarp_gf_and_subscription(self):
        job = self.upload(
            [self.row("ZAR1A11", "SS-ZARP", kind="RAC") + ["RECEBIMENTO", "ZARP"]],
            headings=["Etapa Secundária", "Grupo RAC"],
        )
        self.assertFalse(Episode.objects.exists())
        self.confirm(job)
        zarp = Episode.objects.select_related("vehicle").get()
        self.assertEqual(zarp.vehicle.segment, "RAC")
        self.assertEqual(zarp.segment_detail, "ZARP")
        self.assertEqual(zarp.bi_secondary_stage, "RECEBIMENTO")
        self.assertEqual(zarp.stage.name, "EM SERVICO")
        self.assertEqual(zarp.status.name, "EM SERVICO")
        self.confirm(
            self.upload(
                [
                    self.row("GFA1A11", "SS-GF") + ["  AGUARDANDO  \n PEÇAS "],
                    self.row("ASG1A11", "SS-AS", kind="ASSINATURA") + ["EM SERVIÇO"],
                ],
                segment="GF",
                headings=[" ETAPA_SECUNDARIA "],
            )
        )
        self.assertEqual(
            Episode.objects.get(service_order="SS-GF").bi_secondary_stage,
            "AGUARDANDO PEÇAS",
        )
        subscription = Episode.objects.select_related("vehicle").get(
            service_order="SS-AS"
        )
        self.assertEqual(subscription.vehicle.segment, "MEOO")
        self.assertEqual(subscription.bi_secondary_stage, "EM SERVIÇO")

    def test_preview_keeps_current_stage_and_missing_column_clears_stale_information(
        self,
    ):
        first = self.row("RAC1A11", "SS-RAC", kind="RAC")
        self.confirm(self.upload([first + ["PEÇAS"]], headings=["Etapa Secundária"]))
        preview = self.upload([first + ["RECEBIMENTO"]], headings=["Etapa Secundária"])
        self.assertEqual(Episode.objects.get().bi_secondary_stage, "PEÇAS")
        self.confirm(preview)
        self.assertEqual(Episode.objects.get().bi_secondary_stage, "RECEBIMENTO")
        self.confirm(self.upload([first], optional=False))
        self.assertEqual(Episode.objects.get().bi_secondary_stage, "")

    def test_saved_file_recovery_preserves_manual_followup_and_is_idempotent(self):
        self.confirm(
            self.upload(
                [self.row("RAC1A11", "SS-RAC", kind="RAC") + ["AGUARDANDO PEÇAS"]],
                headings=["Etapa Secundária"],
            )
        )
        episode = Episode.objects.get()
        manual = Stage.objects.create(name="Etapa manual")
        status = Status.objects.create(name="Status manual", stage=manual)
        register_update(
            episode=episode, user=self.admin, comment="Histórico preservado"
        )
        Episode.objects.filter(pk=episode.pk).update(
            stage=manual, status=status, assigned_to=self.admin, bi_secondary_stage=""
        )
        before = Episode.objects.values().get(pk=episode.pk)
        self.assertEqual(refresh_saved_bases()["vehicle_details"], 1)
        after = Episode.objects.values().get(pk=episode.pk)
        self.assertEqual(after.pop("bi_secondary_stage"), "AGUARDANDO PEÇAS")
        before.pop("bi_secondary_stage")
        self.assertEqual(after, before)
        self.assertTrue(episode.updates.filter(comment="Histórico preservado").exists())
        self.assertEqual(refresh_saved_bases()["vehicle_details"], 0)

    def test_recovery_requires_current_presence_and_matching_confirmation_timestamp(
        self,
    ):
        job = self.upload(
            [
                self.row(f"RAC{index}A00", f"SS-{index}", kind="RAC") + ["PEÇAS"]
                for index in range(3)
            ],
            headings=["Etapa Secundária"],
        )
        self.confirm(job)
        episodes = list(Episode.objects.order_by("pk"))
        Episode.objects.update(bi_primary_stage="", bi_secondary_stage="")
        Episode.objects.filter(pk=episodes[1].pk).update(bi_present=False)
        Episode.objects.filter(pk=episodes[2].pk).update(
            bi_last_sync=job.confirmed_at + timedelta(seconds=1)
        )
        self.assertEqual(refresh_saved_bases()["vehicle_details"], 1)
        for index, episode in enumerate(episodes):
            episode.refresh_from_db()
            self.assertEqual(episode.bi_secondary_stage, "PEÇAS" if index == 0 else "")
            self.assertEqual(
                episode.bi_primary_stage, "EM SERVICO" if index == 0 else ""
            )


class PrimaryStageImportTests(TestCase):
    row = imports.MonitoringImportSyncTests.row
    upload = details.VehicleDetailsTests.upload
    confirm = imports.MonitoringImportSyncTests.confirm

    def setUp(self):
        imports.MonitoringImportSyncTests.setUp(self)

    def test_gf_and_subscription_primary_stages_are_saved_only_on_confirmation(self):
        gf = self.row("GFA1A11", "SS-GF")
        subscription = self.row("ASG1A11", "SS-AS", kind="ASSINATURA")
        gf[3], subscription[3] = "  EM  \n SERVIÇO ", "RECEBIMENTO"
        job = self.upload([gf, subscription], segment="GF", optional=False)
        self.assertFalse(Episode.objects.exists())
        self.confirm(job)
        self.assertEqual(
            dict(Episode.objects.values_list("service_order", "bi_primary_stage")),
            {"SS-GF": "EM SERVIÇO", "SS-AS": "RECEBIMENTO"},
        )
        self.assertEqual(
            set(Episode.objects.values_list("bi_secondary_stage", flat=True)), {""}
        )
        gf[3] = "PEÇAS"
        preview = self.upload([gf], segment="GF", optional=False)
        self.assertEqual(
            Episode.objects.get(service_order="SS-GF").bi_primary_stage, "EM SERVIÇO"
        )
        self.confirm(preview)
        self.assertEqual(
            Episode.objects.get(service_order="SS-GF").bi_primary_stage, "PEÇAS"
        )
        self.assertEqual(
            Episode.objects.get(service_order="SS-AS").bi_primary_stage, "RECEBIMENTO"
        )

    def test_primary_stage_recovery_preserves_manual_followup_and_is_idempotent(self):
        row = self.row("GFA1A11", "SS-GF")
        row[3] = "RECEBIMENTO"
        self.confirm(self.upload([row], segment="GF", optional=False))
        episode = Episode.objects.get()
        manual = Stage.objects.create(name="Etapa manual GF")
        status = Status.objects.create(name="Status manual GF", stage=manual)
        register_update(
            episode=episode, user=self.admin, comment="Contato GF preservado"
        )
        Episode.objects.filter(pk=episode.pk).update(
            stage=manual, status=status, assigned_to=self.admin, bi_primary_stage=""
        )
        before = Episode.objects.values().get(pk=episode.pk)
        self.assertEqual(refresh_saved_bases()["vehicle_details"], 1)
        after = Episode.objects.values().get(pk=episode.pk)
        self.assertEqual(after.pop("bi_primary_stage"), "RECEBIMENTO")
        before.pop("bi_primary_stage")
        self.assertEqual(after, before)
        self.assertTrue(
            episode.updates.filter(comment="Contato GF preservado").exists()
        )
        self.assertEqual(refresh_saved_bases()["vehicle_details"], 0)


class SecondaryStageDashboardTests(TestCase):
    supplier = fixtures.TechnicianFilterTests.supplier
    episode = fixtures.TechnicianFilterTests.episode

    def setUp(self):
        fixtures.TechnicianFilterTests.setUp(self)
        Episode.objects.update(bi_present=False)
        Episode.objects.filter(pk=self.a1.pk).update(
            bi_present=True, bi_primary_stage="PEÇAS", bi_secondary_stage="OUTRA GF"
        )
        Episode.objects.filter(pk=self.a2.pk).update(
            bi_present=True, bi_secondary_stage="RECEBIMENTO", segment_detail="ZARP"
        )
        self.subscription = self.episode("ASG1A11", self.supplier_a, segment="MEOO")
        self.subscription.bi_primary_stage = "PEÇAS"
        self.subscription.save()

    def dashboard(self, **values):
        response = self.client.get(
            reverse("dashboard") + "?" + urlencode(values, doseq=True)
        )
        self.assertEqual(response.status_code, 200)
        return response

    def groups(self, response):
        return {
            group["key"]: group for group in response.context["secondary_stage_groups"]
        }

    def test_source_groups_and_secondary_counts_are_below_portfolio_criticality(self):
        response = self.dashboard()
        groups = self.groups(response)
        self.assertEqual(groups["rac"]["total"], 1)
        self.assertEqual(
            groups["rac"]["stages"], [{"label": "RECEBIMENTO", "count": 1}]
        )
        self.assertEqual(groups["gf"]["total"], 2)
        self.assertEqual(groups["gf"]["stages"], [{"label": "PEÇAS", "count": 2}])
        html = response.content.decode()
        self.assertLess(
            html.index('id="risk-title"'), html.index('id="secondary-stage-rac"')
        )
        self.assertLess(
            html.index('id="secondary-stage-rac"'),
            html.index('id="secondary-stage-gf"'),
        )
        self.assertContains(response, "RAC + ZARP")
        self.assertContains(response, "GF + ASSINATURA")

    def test_several_ss_count_once_per_stage_and_conflicting_stages_remain_visible(
        self,
    ):
        duplicate = Episode.objects.get(pk=self.a1.pk)
        duplicate.pk = None
        duplicate.service_order = "SEGUNDA-SS"
        duplicate.bi_primary_stage = "  pecas  "
        duplicate.save()
        group = self.groups(self.dashboard())["gf"]
        self.assertEqual(group["total"], 2)
        self.assertEqual(group["stages"][0]["count"], 2)
        self.assertFalse(group["overlap"])
        duplicate.bi_primary_stage = "EM SERVIÇO"
        duplicate.save()
        response = self.dashboard()
        group = self.groups(response)["gf"]
        self.assertEqual(group["total"], 2)
        self.assertEqual(sum(stage["count"] for stage in group["stages"]), 3)
        self.assertTrue(group["overlap"])
        self.assertContains(
            response, "Uma placa com SS em etapas diferentes aparece em cada etapa"
        )

    def test_multiple_operational_filters_apply_to_both_groups(self):
        response = self.dashboard(
            regiao=[str(self.north.pk), str(self.south.pk)],
            tecnico=[fixtures.TECHNICIAN, fixtures.OTHER],
            fornecedor=[self.supplier_a.tax_id, self.supplier_a2.tax_id],
            segmento=["GF", "ASSINATURA"],
        )
        self.assertEqual(self.groups(response)["rac"]["total"], 0)
        self.assertEqual(self.groups(response)["gf"]["total"], 2)
        response = self.dashboard(regiao=str(self.south.pk), segmento="RAC")
        self.assertEqual(self.groups(response)["rac"]["total"], 1)
        self.assertEqual(self.groups(response)["gf"]["total"], 0)

    def test_private_supplier_secondary_stage_does_not_expand_the_portfolio(self):
        Episode.objects.filter(pk=self.b.pk).update(
            bi_present=True, bi_primary_stage="ETAPA PRIVADA"
        )
        self.client.force_login(self.owner)
        response = self.dashboard()
        self.assertEqual(self.groups(response)["gf"]["total"], 2)
        self.assertNotContains(response, "ETAPA PRIVADA")

    def test_closed_absent_and_deleted_episodes_are_excluded_from_both_displays(self):
        Episode.objects.filter(pk=self.a1.pk).update(closed_at=timezone.now())
        Episode.objects.filter(pk=self.a2.pk).update(is_deleted=True)
        Episode.objects.filter(pk=self.subscription.pk).update(bi_present=False)
        response = self.dashboard()
        for group in self.groups(response).values():
            self.assertEqual(group["total"], 0)
            self.assertEqual(group["stages"], [])
        self.assertContains(
            response, "Sem placas deste grupo nos filtros selecionados.", count=2
        )

    def test_missing_primary_stage_is_explicit_and_imported_labels_are_escaped(self):
        Episode.objects.filter(pk=self.a1.pk).update(bi_primary_stage="  ")
        Episode.objects.filter(pk=self.subscription.pk).update(bi_primary_stage="")
        self.assertEqual(
            self.groups(self.dashboard())["gf"]["stages"],
            [{"label": "Não informada", "count": 2}],
        )
        Episode.objects.filter(pk=self.a1.pk).update(
            bi_primary_stage='<img src=x onerror="alert(1)">'
        )
        response = self.dashboard()
        self.assertNotContains(response, '<img src=x onerror="alert(1)">')
        self.assertContains(response, "&lt;img src=x onerror=&quot;")
        self.assertContains(response, 'aria-valuetext="1 placa de 2 no grupo"')

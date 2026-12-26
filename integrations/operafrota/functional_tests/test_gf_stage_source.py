from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from corporate_access.models import CorporateIdentity
from imports_app.recovery import read_confirmed_job, refresh_saved_bases
from tracking.models import Episode
from vehicles.models import Supplier
from . import test_monitoring_import_sync as imports
from . import test_vehicle_details as details


@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "gf-stage-source-tests",
        }
    }
)
class GFStageSourceTests(TestCase):
    row = imports.MonitoringImportSyncTests.row
    upload = details.VehicleDetailsTests.upload
    confirm = imports.MonitoringImportSyncTests.confirm

    def setUp(self):
        imports.MonitoringImportSyncTests.setUp(self)
        cache.clear()

    def source(self, rows):
        job = self.upload(rows, segment="GF", headings=["Etapa Secundária"])
        self.confirm(job)
        return job

    def dashboard(self, **values):
        response = self.client.get(reverse("dashboard"), values)
        self.assertEqual(response.status_code, 200)
        return response

    def stages(self, response, group="gf"):
        result = next(
            item
            for item in response.context["secondary_stage_groups"]
            if item["key"] == group
        )
        return {item["label"]: item["count"] for item in result["stages"]}

    def test_gf_and_subscription_bars_read_confirmed_file_when_followup_field_is_empty(
        self,
    ):
        self.source(
            [
                self.row("GFA1A11", "SS-GF") + ["EM ANÁLISE"],
                self.row("ASG1A11", "SS-AS", kind="ASSINATURA")
                + ["ORÇAMENTOS APROVADOS"],
            ]
        )
        Episode.objects.update(bi_secondary_stage="")
        before = list(Episode.objects.order_by("pk").values())
        response = self.dashboard()
        self.assertEqual(
            self.stages(response), {"EM ANÁLISE": 1, "ORÇAMENTOS APROVADOS": 1}
        )
        self.assertNotContains(response, ">Não informada</span>")
        self.assertEqual(list(Episode.objects.order_by("pk").values()), before)

    def test_latest_confirmation_wins_and_preview_does_not_change_the_bars(self):
        row = self.row("GFA1A11", "SS-GF")
        self.source([row + ["PEÇAS"]])
        preview = self.upload(
            [row + ["EM SERVIÇO"]], segment="GF", headings=["Etapa Secundária"]
        )
        Episode.objects.update(bi_secondary_stage="ETAPA DESATUALIZADA")
        self.assertEqual(self.stages(self.dashboard()), {"PEÇAS": 1})
        self.confirm(preview)
        Episode.objects.update(bi_secondary_stage="")
        self.assertEqual(self.stages(self.dashboard()), {"EM SERVIÇO": 1})

    def test_gf_only_upload_keeps_subscription_stages_from_latest_mixed_source(self):
        self.source(
            [
                self.row("GFA1A11", "SS-GF") + ["PEÇAS"],
                self.row("ASG1A11", "SS-AS", kind="MEOO") + ["AGUARDANDO ENVIO"],
            ]
        )
        self.source([self.row("GFA1A11", "SS-GF") + ["EM ANÁLISE"]])
        Episode.objects.update(bi_secondary_stage="")
        self.assertEqual(
            self.stages(self.dashboard()), {"EM ANÁLISE": 1, "AGUARDANDO ENVIO": 1}
        )

    def test_new_source_without_secondary_column_does_not_restore_older_stage(self):
        row = self.row("GFA1A11", "SS-GF")
        self.source([row + ["PEÇAS"]])
        self.confirm(self.upload([row], segment="GF", optional=False))
        Episode.objects.update(bi_secondary_stage="VALOR ANTIGO")
        self.assertEqual(self.stages(self.dashboard()), {"Não informada": 1})

    def test_missing_latest_file_does_not_resurrect_an_older_confirmed_stage(self):
        row = self.row("GFA1A11", "SS-GF")
        self.source([row + ["PEÇAS ANTIGAS"]])
        latest = self.source([row + ["EM ANÁLISE"]])
        latest.stored_file.delete(save=False)
        Episode.objects.update(bi_secondary_stage="")
        self.assertEqual(self.stages(self.dashboard()), {"Não informada": 1})

    def test_source_cache_reuses_parsing_and_new_confirmation_refreshes_immediately(
        self,
    ):
        row = self.row("GFA1A11", "SS-GF")
        self.source([row + ["EM ANÁLISE"]])
        with patch(
            "imports_app.secondary_stages.read_confirmed_job", wraps=read_confirmed_job
        ) as read:
            self.assertEqual(self.stages(self.dashboard()), {"EM ANÁLISE": 1})
            self.assertEqual(self.stages(self.dashboard()), {"EM ANÁLISE": 1})
            self.assertEqual(read.call_count, 1)
            self.source([row + ["PEÇAS"]])
            self.assertEqual(self.stages(self.dashboard()), {"PEÇAS": 1})
            self.assertEqual(read.call_count, 2)

    def test_file_rows_remain_scoped_to_authorized_plates_and_exact_service_order(self):
        self.source(
            [
                self.row("GFA1A11", "SS-GF", supplier="1") + ["EM ANÁLISE"],
                self.row("GFB1A11", "SS-PRIVADA", supplier="2") + ["ETAPA PRIVADA"],
            ]
        )
        owner = get_user_model().objects.create_user(
            "gf_owner", email="gf.owner.fixture@localiza.com"
        )
        CorporateIdentity.objects.create(
            user=owner, email=owner.email, verified_at=timezone.now()
        )
        owner.user_permissions.add(Permission.objects.get(codename="view_episode"))
        allowed = Episode.objects.select_related("supplier").get(service_order="SS-GF")
        allowed.supplier.owner = owner
        allowed.supplier.save()
        Episode.objects.update(bi_secondary_stage="")
        self.client.force_login(owner)
        response = self.dashboard()
        self.assertEqual(self.stages(response), {"EM ANÁLISE": 1})
        self.assertNotContains(response, "ETAPA PRIVADA")
        allowed.service_order = "OUTRA-SS"
        allowed.bi_secondary_stage = ""
        allowed.save()
        self.assertEqual(self.stages(self.dashboard()), {"Não informada": 1})

        changed = Supplier.objects.create(
            tax_id="3" * 14,
            display_name="Fornecedor atual",
            legal_name="Fornecedor atual",
            owner=owner,
        )
        allowed.service_order = "SS-GF"
        allowed.supplier = changed
        allowed.save()
        self.assertEqual(self.stages(self.dashboard()), {"Não informada": 1})

    def test_rac_filter_keeps_original_source_and_does_not_open_gf_files(self):
        rac = self.upload(
            [self.row("RAC1A11", "SS-RAC", kind="RAC") + ["ETAPA RAC"]],
            headings=["Etapa Secundária"],
        )
        self.confirm(rac)
        self.source([self.row("GFA1A11", "SS-GF") + ["ETAPA GF"]])
        with patch("imports_app.secondary_stages.read_confirmed_job") as read:
            response = self.dashboard(segmento="RAC")
            self.assertEqual(self.stages(response, "rac"), {"ETAPA RAC": 1})
            read.assert_not_called()

    def test_secondary_stage_is_used_after_revert_even_with_legacy_primary_data(self):
        row = self.row("GFA1A11", "SS-GF")
        row[3] = "ETAPA PRIMÁRIA"
        self.source([row + ["PEÇAS"]])
        Episode.objects.update(
            bi_primary_stage="VALOR PRIMÁRIO LEGADO", bi_secondary_stage=""
        )
        before = list(Episode.objects.values())
        response = self.dashboard()
        self.assertEqual(self.stages(response), {"PEÇAS": 1})
        self.assertContains(response, "Etapa secundária · GF + ASSINATURA")
        self.assertNotContains(response, "Etapa primária · GF + ASSINATURA")
        self.assertEqual(list(Episode.objects.values()), before)

    def test_existing_primary_data_survives_new_import_and_secondary_recovery(self):
        row = self.row("GFA1A11", "SS-GF")
        self.source([row + ["PEÇAS"]])
        Episode.objects.update(bi_primary_stage="VALOR PRIMÁRIO LEGADO")
        self.source([row + ["RECEBIMENTO"]])
        self.assertEqual(
            Episode.objects.get().bi_primary_stage, "VALOR PRIMÁRIO LEGADO"
        )
        Episode.objects.update(bi_secondary_stage="")
        refresh_saved_bases()
        episode = Episode.objects.get()
        self.assertEqual(episode.bi_secondary_stage, "RECEBIMENTO")
        self.assertEqual(episode.bi_primary_stage, "VALOR PRIMÁRIO LEGADO")

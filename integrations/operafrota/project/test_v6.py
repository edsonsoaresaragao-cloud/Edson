from io import BytesIO
from datetime import timedelta
from decimal import Decimal
from openpyxl import Workbook
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.utils import timezone
from vehicles.models import Vehicle, Region
from tracking.models import Episode, Stage, Status, DailySnapshot
from tracking.monitoring import monitoring_state
from imports_app.models import ImportJob
from imports_app.services import preview, confirm
from suppliers.templatetags.nps_display import nps_br
from corporate_access.models import CorporateIdentity


class V6Tests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser(
            "adm", "adm.fixture@localiza.com", "StrongPass123!"
        )
        CorporateIdentity.objects.create(
            user=self.user, email=self.user.email, verified_at=timezone.now()
        )
        self.region = Region.objects.create(name="NDE1", code="NDE1")
        self.stage = Stage.objects.create(name="EM SERVICO")
        self.status = Status.objects.create(name="EM SERVICO", stage=self.stage)

    def job(self, segment, rows):
        wb = Workbook()
        ws = wb.active
        ws.title = "Base"
        for row in rows:
            ws.append(row)
        b = BytesIO()
        wb.save(b)
        job = ImportJob.objects.create(
            user=self.user, original_name="teste.xlsx", segment=segment
        )
        job.stored_file.save("teste.xlsx", ContentFile(b.getvalue()), save=True)
        self.addCleanup(lambda: job.stored_file.delete(save=False))
        return job

    def test_nps_format(self):
        self.assertEqual(nps_br(Decimal("100.00")), "100")
        self.assertEqual(nps_br(Decimal("83.335")), "83,34")
        self.assertEqual(nps_br(Decimal("0")), "0")

    def test_monitoring(self):
        v = Vehicle.objects.create(plate="ABC1D23", segment="GF")
        e = Episode.objects.create(
            vehicle=v,
            service_order="SS1",
            region=self.region,
            stage=self.stage,
            status=self.status,
            entry_at=timezone.now(),
            created_by=self.user,
        )
        self.assertEqual(monitoring_state(e), "unmonitored")
        e.last_update_at = timezone.now()
        self.assertEqual(monitoring_state(e), "overdue")
        e.next_action_at = timezone.now() + timedelta(days=1)
        self.assertEqual(monitoring_state(e), "on_time")

    def test_independent_imports(self):
        gf = self.job(
            "GF",
            [
                [
                    "Placa",
                    "SS",
                    "Distrital",
                    "Etapa Primária",
                    "Tempo Parado (dias)",
                    "Nome Fornecedor",
                    "CNPJ Fornecedor",
                ],
                [
                    "ABC1D23",
                    "GF1",
                    "NDE1",
                    "EM SERVICO",
                    15,
                    "OFICINA",
                    "12345678000199",
                ],
            ],
        )
        rac = self.job(
            "RAC",
            [
                [
                    "Placa",
                    "SS",
                    "Distrito",
                    "Etapa Primária",
                    "Tempo na Situação (Dias)",
                    "Fornecedor",
                    "CNPJ Fornecedor",
                ],
                [
                    "DEF2G45",
                    "RAC1",
                    "NDE1",
                    "EM SERVICO",
                    65,
                    "OFICINA",
                    "12345678000199",
                ],
            ],
        )
        self.assertEqual(preview(gf)["total"], 1)
        self.assertEqual(preview(rac)["total"], 1)
        confirm(gf, "", self.user)
        confirm(rac, "", self.user)
        self.assertEqual(Vehicle.objects.filter(segment="GF").count(), 1)
        self.assertEqual(Vehicle.objects.filter(segment="RAC").count(), 1)
        self.assertEqual(DailySnapshot.objects.count(), 2)
        self.assertTrue(Episode.objects.get(service_order="GF1").bi_present)
        self.assertTrue(Episode.objects.get(service_order="RAC1").bi_present)

    def test_dashboard_and_monitoring_render(self):
        from django.contrib.auth.models import Permission

        self.user.user_permissions.add(Permission.objects.get(codename="view_episode"))
        self.client.force_login(self.user)
        self.assertEqual(self.client.get("/?segmento=GF").status_code, 200)
        self.assertEqual(self.client.get("/veiculos/?segmento=RAC").status_code, 200)

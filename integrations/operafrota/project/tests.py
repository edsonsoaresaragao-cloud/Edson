from django.test import TestCase, Client
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db import IntegrityError
from django.utils import timezone
from vehicles.models import Vehicle, Region
from vehicles.validators import normalize_plate
from tracking.models import Stage, Status, Episode, CriticalityParameter, Update
from corporate_access.models import CorporateIdentity
from tracking.services import (
    register_update,
    close_episode,
    reopen_episode,
    calculate_severity,
)


class CoreTests(TestCase):
    def setUp(self):
        self.u = get_user_model().objects.create_user(
            "op", email="op.fixture@localiza.com", password="SenhaForte123!"
        )
        CorporateIdentity.objects.create(
            user=self.u, email=self.u.email, verified_at=timezone.now()
        )
        self.r = Region.objects.create(name="Teste", code="TST")
        self.v = Vehicle.objects.create(plate="ABC1D23", segment="GF")
        self.s = Stage.objects.create(name="Recebimento")
        self.st = Status.objects.create(name="Recebido", stage=self.s)
        self.e = Episode.objects.create(
            vehicle=self.v,
            service_order="SS1",
            region=self.r,
            stage=self.s,
            status=self.st,
            entry_at=timezone.now() - timezone.timedelta(days=10),
            created_by=self.u,
            assigned_to=self.u,
        )

    def test_login_required(self):
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_plate_normalization(self):
        self.assertEqual(normalize_plate("abc-1d23"), "ABC1D23")

    def test_duplicate_active_episode(self):
        with self.assertRaises(IntegrityError):
            Episode.objects.create(
                vehicle=self.v,
                service_order="SS1",
                region=self.r,
                stage=self.s,
                status=self.st,
                entry_at=timezone.now(),
                created_by=self.u,
            )

    def test_days_idle(self):
        self.assertGreaterEqual(self.e.days_idle, 10)

    def test_update_history_audit(self):
        register_update(episode=self.e, user=self.u, comment="Contato realizado")
        self.assertEqual(Update.objects.count(), 1)
        self.assertTrue(self.e.updates.exists())

    def test_close_reopen(self):
        close_episode(self.e, self.u, "Liberado")
        self.e.refresh_from_db()
        self.assertIsNotNone(self.e.closed_at)
        reopen_episode(self.e, self.u, "Retorno")
        self.e.refresh_from_db()
        self.assertIsNone(self.e.closed_at)

    def test_criticality_configurable(self):
        CriticalityParameter.objects.create(
            name="Padrão",
            yellow_days=5,
            red_days=9,
            stale_yellow_hours=999,
            stale_red_hours=999,
        )
        self.assertEqual(calculate_severity(self.e), "red")

    def test_permission_denied(self):
        self.client.login(
            username="op", email="op.fixture@localiza.com", password="SenhaForte123!"
        )
        self.assertEqual(self.client.get("/veiculos/").status_code, 403)

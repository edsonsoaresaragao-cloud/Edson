from datetime import timedelta
from io import BytesIO, StringIO
from unittest.mock import patch
from PIL import Image
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from django.urls import reverse
from corporate_access.models import CorporateIdentity
from tracking.models import Episode, Stage, Status, Update, UpdatePhoto
from vehicles.models import Vehicle, Supplier, Region
from suppliers.models import NPSSnapshot, SupplierVisit

PASSWORD = "Synthetic-Access-Test-12!"


class PortfolioTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user(
            "owner", email="owner.fixture@localiza.com", password=PASSWORD
        )
        self.other = User.objects.create_user(
            "other", email="other.fixture@localiza.com", password=PASSWORD
        )
        self.admin = User.objects.create_superuser(
            "admin", "admin.fixture@localiza.com", PASSWORD
        )
        for user in [self.owner, self.other, self.admin]:
            CorporateIdentity.objects.create(
                user=user, email=user.email, verified_at=timezone.now()
            )
        self.owner.user_permissions.add(
            *Permission.objects.filter(
                codename__in=[
                    "view_episode",
                    "view_update",
                    "add_update",
                    "change_episode",
                    "reopen_episode",
                    "view_vehicle",
                    "export_episode",
                    "change_supplier",
                    "add_suppliervisit",
                ]
            )
        )
        self.region = Region.objects.create(name="Distrito de teste", code="FIX")
        self.stage = Stage.objects.create(name="Recebimento")
        self.status = Status.objects.create(name="Recebido", stage=self.stage)
        self.mine = Supplier.objects.create(
            tax_id="11111111000111",
            legal_name="Fornecedor Carteira Teste",
            display_name="Fornecedor Carteira Teste",
            owner=self.owner,
            region=self.region,
        )
        self.foreign = Supplier.objects.create(
            tax_id="22222222000122",
            legal_name="Fornecedor Fora Carteira",
            display_name="Fornecedor Fora Carteira",
            owner=self.other,
            region=self.region,
        )
        self.own_episode = self.episode("ABC1D23", "MINHA-SS", self.mine, self.owner)
        self.foreign_episode = self.episode(
            "DEF2G45", "OUTRA-SS", self.foreign, self.other
        )
        NPSSnapshot.objects.create(
            supplier=self.mine,
            reference_period=timezone.localdate(),
            nps=80,
            responses=10,
        )
        NPSSnapshot.objects.create(
            supplier=self.foreign,
            reference_period=timezone.localdate(),
            nps=-20,
            responses=10,
        )
        self.client.force_login(self.owner)

    def episode(self, plate, order, supplier, assigned):
        v = Vehicle.objects.create(plate=plate, segment="GF")
        return Episode.objects.create(
            vehicle=v,
            service_order=order,
            supplier=supplier,
            assigned_to=assigned,
            region=self.region,
            stage=self.stage,
            status=self.status,
            entry_at=timezone.now() - timedelta(days=3),
            created_by=self.admin,
        )

    def test_lists_dashboard_and_nps_are_scoped(self):
        response = self.client.get("/veiculos/")
        self.assertContains(response, self.own_episode.vehicle.plate)
        self.assertNotContains(response, self.foreign_episode.vehicle.plate)
        for path in ["/", "/fornecedores/", "/fornecedores/nps/"]:
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertNotContains(response, self.foreign.display_name)
        self.assertIsNone(self.client.get("/").context["previous_stock"])

    def test_guessed_episode_and_supplier_ids_do_not_bypass_portfolio(self):
        for path in [
            f"/acompanhamento/{self.foreign_episode.pk}/",
            f"/acompanhamento/{self.foreign_episode.pk}/atualizar/",
            f"/acompanhamento/{self.foreign_episode.pk}/finalizar/",
            f"/fornecedores/{self.foreign.pk}/",
        ]:
            self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(
            self.client.post(
                f"/acompanhamento/{self.foreign_episode.pk}/atualizar/",
                {"comment": "Não pode alterar"},
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                f"/fornecedores/{self.foreign.pk}/responsavel/",
                {"owner": self.owner.pk},
            ).status_code,
            404,
        )
        self.foreign.refresh_from_db()
        self.assertEqual(self.foreign.owner, self.other)
        self.assertFalse(Update.objects.filter(episode=self.foreign_episode).exists())

    def test_export_does_not_contain_foreign_rows(self):
        response = self.client.get(reverse("vehicles:export_csv"))
        self.assertEqual(response.status_code, 200)
        self.assertIn(self.own_episode.vehicle.plate, response.content.decode())
        self.assertNotIn(self.foreign_episode.vehicle.plate, response.content.decode())

    def test_visit_form_cannot_select_foreign_supplier(self):
        response = self.client.get("/fornecedores/visitas/nova/")
        self.assertQuerySetEqual(
            response.context["form"].fields["supplier"].queryset, [self.mine]
        )
        response = self.client.post(
            "/fornecedores/visitas/nova/",
            {
                "supplier": self.foreign.pk,
                "visited_at": timezone.localdate().isoformat(),
                "visit_type": "presencial",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.assertFalse(SupplierVisit.objects.exists())

    def test_manager_can_read_all_portfolios(self):
        self.owner.user_permissions.add(
            Permission.objects.get(codename="view_all_episodes")
        )
        response = self.client.get("/veiculos/")
        self.assertContains(response, self.foreign_episode.vehicle.plate)
        self.assertEqual(
            self.client.get(f"/fornecedores/{self.foreign.pk}/").status_code, 200
        )

    def test_staff_flag_does_not_grant_global_django_admin_access(self):
        self.owner.is_staff = True
        self.owner.save()
        response = self.client.get("/admin/tracking/episode/")
        self.assertNotEqual(response.status_code, 200)
        self.assertNotIn(self.foreign_episode.vehicle.plate, response.content.decode())

    def test_image_endpoint_enforces_episode_scope(self):
        image = BytesIO()
        Image.new("RGB", (10, 10), (0, 128, 0)).save(image, "PNG")
        update = Update.objects.create(
            episode=self.foreign_episode, author=self.other, comment="Imagem de teste"
        )
        photo = UpdatePhoto.objects.create(
            update=update,
            uploaded_by=self.other,
            image=SimpleUploadedFile(
                "fixture.png", image.getvalue(), content_type="image/png"
            ),
        )
        self.addCleanup(lambda: photo.image.delete(save=False))
        self.assertEqual(
            self.client.get(f"/acompanhamento/fotos/{photo.pk}/").status_code, 404
        )
        self.client.force_login(self.admin)
        response = self.client.get(f"/acompanhamento/fotos/{photo.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertIn("no-store", response["Cache-Control"])
        response.close()

    def test_update_preserves_assignee_for_operator(self):
        self.owner.user_permissions.remove(
            Permission.objects.get(codename="change_episode")
        )
        response = self.client.post(
            f"/acompanhamento/{self.own_episode.pk}/atualizar/",
            {
                "comment": "Contato de teste",
                "assigned_to": self.other.pk,
                "status": self.status.pk,
            },
        )
        self.assertEqual(response.status_code, 302)
        self.own_episode.refresh_from_db()
        self.assertEqual(self.own_episode.assigned_to, self.owner)
        self.assertEqual(self.own_episode.updates.count(), 1)

    def test_owner_setup_preserves_account_id_and_requires_email_confirmation(self):
        output = StringIO()
        with patch(
            "builtins.input",
            side_effect=[self.admin.username, "novo.admin.fixture@localiza.com"],
        ), patch(
            "corporate_access.management.commands.operafrota_owner.getpass",
            side_effect=[PASSWORD, PASSWORD],
        ):
            call_command("operafrota_owner", stdout=output)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_superuser)
        self.assertEqual(self.admin.email, "novo.admin.fixture@localiza.com")
        self.assertEqual(self.own_episode.created_by_id, self.admin.pk)
        self.assertIsNone(CorporateIdentity.objects.get(user=self.admin).verified_at)
        self.assertNotIn(PASSWORD, output.getvalue())

    def test_operator_can_update_contact_without_reassigning_inactive_assignee(self):
        self.owner.user_permissions.remove(
            Permission.objects.get(codename="change_episode")
        )
        self.other.is_active = False
        self.other.save()
        self.own_episode.assigned_to = self.other
        self.own_episode.save()
        response = self.client.post(
            f"/acompanhamento/{self.own_episode.pk}/atualizar/",
            {
                "comment": "Contato de teste com responsável inativo",
                "status": self.status.pk,
            },
        )
        self.assertEqual(response.status_code, 302)
        self.own_episode.refresh_from_db()
        self.assertEqual(self.own_episode.assigned_to, self.other)
        self.assertEqual(self.own_episode.updates.count(), 1)

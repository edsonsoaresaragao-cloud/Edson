"""A trusted ADMINISTRADOR profile must work without becoming a Django superuser."""

from datetime import date
from io import BytesIO, StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import Workbook

from accounts.roles import ADMINISTRATOR_GROUP, is_operafrota_admin
from accounts.user_management import status_block_reason
from corporate_access.models import CorporateIdentity
from imports_app.models import ImportJob
from suppliers.models import NPSResponse
from tracking.models import Episode, Stage, Status
from vehicles.models import Region, Supplier, Vehicle

PASSWORD = "Synthetic-Administrator-Role-12!"


class AdministratorRoleTests(TestCase):
    def setUp(self):
        self.User = get_user_model()
        call_command("setup_roles", stdout=StringIO())
        self.profile = Group.objects.get(name=ADMINISTRATOR_GROUP)
        self.master = self.User.objects.create_superuser(
            "master_role_fixture", "master.role.fixture@localiza.com", PASSWORD
        )
        self.named_admin = self.User.objects.create_user(
            "profile_role_fixture",
            email="profile.role.fixture@localiza.com",
            password=PASSWORD,
            first_name="Perfil",
            last_name="Administrador",
        )
        self.named_admin.groups.add(self.profile)
        self.manager = self.User.objects.create_user(
            "manager_role_fixture", email="manager.role.fixture@localiza.com"
        )
        self.manager.groups.add(Group.objects.get(name="GESTOR"))
        self.target = self.User.objects.create_user(
            "target_role_fixture", email="target.role.fixture@localiza.com"
        )
        for user in [self.master, self.named_admin, self.manager, self.target]:
            CorporateIdentity.objects.create(
                user=user, email=user.email, verified_at=timezone.now()
            )
        self.region = Region.objects.create(name="Região perfil fixture", code="PERFIL")
        stage = Stage.objects.create(name="Etapa perfil fixture")
        status = Status.objects.create(name="Situação perfil fixture", stage=stage)
        Episode.objects.create(
            vehicle=Vehicle.objects.create(plate="ADM1A23", segment="GF"),
            region=self.region,
            stage=stage,
            status=status,
            entry_at=timezone.now(),
            created_by=self.master,
        )
        self.client.force_login(self.named_admin)

    def paths(self):
        return [
            reverse("operations:admin_center"),
            reverse("accounts:users"),
            reverse("accounts:user_create"),
            reverse("accounts:user_edit", args=[self.target.pk]),
            reverse("accounts:user_delete", args=[self.target.pk]),
            reverse("imports_app:upload"),
            reverse("operations:network_import"),
            reverse("operations:nps_import"),
        ]

    def payload(self, user, groups=None):
        return {
            "username": user.username,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "email": user.email,
            "is_active": "on",
            "groups": (
                groups
                if groups is not None
                else list(user.groups.values_list("pk", flat=True))
            ),
        }

    def excel(self, headers, rows):
        wb = Workbook()
        ws = wb.active
        ws.append(headers)
        for row in rows:
            ws.append(row)
        content = BytesIO()
        wb.save(content)
        wb.close()
        return SimpleUploadedFile("admin-role-fixture.xlsx", content.getvalue())

    def test_profile_login_shows_admin_menu_and_releases_application_pages(self):
        self.client.logout()
        response = self.client.post(
            reverse("corporate_access:login"),
            {
                "email": self.named_admin.email,
                "password": PASSWORD,
            },
        )
        self.assertRedirects(response, "/")
        dashboard = self.client.get("/")
        self.assertContains(dashboard, "<span>Administração</span>")
        self.assertContains(
            dashboard, '<a class="portal-link" href="/">Portal de Ensino</a>', html=True
        )
        self.assertTrue(dashboard.context["can_administer_operafrota"])
        self.assertEqual(dashboard.context["total"], 1)
        for path in self.paths():
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)
        self.named_admin.refresh_from_db()
        self.assertFalse(self.named_admin.is_superuser)
        self.assertFalse(self.named_admin.is_staff)

    def test_existing_editor_assignment_grants_access_without_promoting_the_account(
        self,
    ):
        self.named_admin.groups.clear()
        old_password = self.named_admin.password
        self.assertEqual(
            self.client.get(reverse("operations:admin_center")).status_code, 302
        )
        owner = Client()
        owner.force_login(self.master)
        response = owner.post(
            reverse("accounts:user_edit", args=[self.named_admin.pk]),
            self.payload(self.named_admin, [self.profile.pk]),
        )
        self.assertRedirects(response, reverse("accounts:users"))
        self.assertEqual(
            self.client.get(reverse("operations:admin_center")).status_code, 200
        )
        self.named_admin.refresh_from_db()
        self.assertEqual(self.named_admin.password, old_password)
        self.assertFalse(self.named_admin.is_superuser)
        self.assertFalse(self.named_admin.is_staff)

    def test_profile_administrator_can_create_edit_and_delete_application_accounts(
        self,
    ):
        response = self.client.post(
            reverse("accounts:user_create"),
            {
                "username": "Nova pessoa — perfil fixture",
                "first_name": "Pessoa",
                "last_name": "Fixture",
                "email": "new.role.fixture@localiza.com",
                "group": Group.objects.get(name="RESPONSAVEL_OPERADOR").pk,
                "password1": PASSWORD,
                "password2": PASSWORD,
                "is_superuser": "on",
                "is_staff": "on",
            },
        )
        self.assertRedirects(response, reverse("accounts:users"))
        created = self.User.objects.get(email="new.role.fixture@localiza.com")
        self.assertFalse(created.is_superuser)
        self.assertFalse(created.is_staff)
        data = self.payload(created)
        data["first_name"] = "Pessoa alterada"
        self.assertRedirects(
            self.client.post(reverse("accounts:user_edit", args=[created.pk]), data),
            reverse("accounts:users"),
        )
        self.assertRedirects(
            self.client.post(reverse("accounts:user_delete", args=[created.pk])),
            reverse("accounts:users"),
        )
        created.refresh_from_db()
        self.assertFalse(created.is_active)
        self.assertIsNotNone(created.profile.access_deleted_at)
        self.assertNotContains(
            self.client.get(reverse("accounts:users")), created.username
        )

    def test_profile_administrator_can_preview_and_confirm_their_bi_import(self):
        response = self.client.post(
            reverse("imports_app:upload"),
            {
                "segment": "GF",
                "file": self.excel(
                    [
                        "Placa",
                        "SS",
                        "Distrital",
                        "Etapa Primária",
                        "Tempo Parado (dias)",
                    ],
                    [["NEW1A23", "SS-ROLE", "PERFIL", "Recebimento", 9]],
                ),
            },
        )
        self.assertEqual(response.status_code, 200)
        job = ImportJob.objects.get(user=self.named_admin)
        self.assertContains(response, "Confirmar importação")
        response = self.client.post(reverse("imports_app:confirm", args=[job.pk]))
        self.assertRedirects(response, reverse("vehicles:list"))
        self.assertTrue(
            Episode.objects.filter(
                vehicle__plate="NEW1A23", created_by=self.named_admin
            ).exists()
        )

    def test_profile_administrator_can_run_network_and_nps_imports(self):
        response = self.client.post(
            reverse("operations:network_import"),
            {
                "file": self.excel(
                    ["DIVISIONAL", "CNPJ", "NOME_FANT", "TÉCNICO", "DISTRITAL"],
                    [
                        [
                            "NDE",
                            "12345678000199",
                            "Fornecedor perfil fixture",
                            "Perfil Administrador",
                            "PERFIL",
                        ]
                    ],
                ),
            },
        )
        self.assertRedirects(response, reverse("suppliers:list"))
        supplier = Supplier.objects.get(tax_id="12345678000199")
        self.assertEqual(supplier.owner, self.named_admin)
        response = self.client.post(
            reverse("operations:nps_import"),
            {
                "file": self.excel(
                    [
                        "Data de Resposta",
                        "Nota",
                        "Fornecedor",
                        "CNPJ Fornecedor",
                        "Comentários",
                        "SS",
                        "Placa",
                    ],
                    [
                        [
                            date(2026, 12, 1),
                            9,
                            supplier.display_name,
                            supplier.tax_id,
                            "Fixture",
                            "SS-ROLE",
                            "NEW1A23",
                        ]
                    ],
                ),
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(NPSResponse.objects.filter(supplier=supplier).count(), 1)

    def test_admin_profile_still_requires_confirmed_email_and_an_active_account(self):
        CorporateIdentity.objects.filter(user=self.named_admin).update(verified_at=None)
        for path in self.paths():
            self.assertIn("/acesso/entrar/", self.client.get(path).url)
        CorporateIdentity.objects.filter(user=self.named_admin).update(
            verified_at=timezone.now()
        )
        self.named_admin.is_active = False
        self.named_admin.save()
        self.assertFalse(is_operafrota_admin(self.named_admin))
        self.client.force_login(self.named_admin)
        self.assertIn(
            "/acesso/entrar/", self.client.get(reverse("operations:admin_center")).url
        )

    def test_manager_staff_and_similarly_named_groups_do_not_grant_administration(self):
        similar = Group.objects.create(name="ADMINISTRADOR_FIXTURE")
        self.target.groups.add(similar)
        self.target.is_staff = True
        self.target.save()
        self.target.user_permissions.set(Permission.objects.all())
        for user in [self.manager, self.target]:
            self.client.force_login(user)
            self.assertNotContains(self.client.get("/"), "<span>Administração</span>")
            for path in self.paths():
                self.assertEqual(self.client.get(path).status_code, 302)
            self.assertEqual(
                self.client.post(reverse("operations:network_import")).status_code, 302
            )

    def test_removing_admin_profile_revokes_administration_in_the_current_session(self):
        self.assertEqual(
            self.client.get(reverse("operations:admin_center")).status_code, 200
        )
        self.named_admin.groups.set([Group.objects.get(name="GESTOR")])
        self.assertEqual(
            self.client.get(reverse("operations:admin_center")).status_code, 302
        )
        self.assertNotContains(self.client.get("/"), "<span>Administração</span>")

    def test_profile_admin_cannot_modify_superusers_or_enter_native_django_admin(self):
        self.named_admin.is_staff = True
        self.named_admin.save()
        for route in ["user_edit", "user_delete", "user_toggle"]:
            path = reverse("accounts:" + route, args=[self.master.pk])
            self.assertEqual(
                self.client.post(path, self.payload(self.master)).status_code, 403
            )
        response = self.client.get(reverse("accounts:users"))
        self.assertNotContains(
            response, reverse("accounts:user_edit", args=[self.master.pk])
        )
        self.assertContains(response, "Conta protegida")
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response.url)
        self.master.refresh_from_db()
        self.assertTrue(self.master.is_superuser)
        self.assertTrue(self.master.is_active)

    def test_admin_profile_cannot_remove_its_own_role_and_last_admin_is_protected(self):
        path = reverse("accounts:user_edit", args=[self.named_admin.pk])
        response = self.client.post(path, self.payload(self.named_admin, []))
        self.assertIn("groups", response.context["form"].errors)
        self.assertTrue(self.named_admin.groups.filter(pk=self.profile.pk).exists())
        self.master.is_active = False
        self.master.save()
        self.assertIn(
            "último administrador",
            status_block_reason(self.target, self.named_admin, False),
        )

    def test_administrator_role_does_not_bypass_csrf_checks(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.named_admin)
        self.assertEqual(
            client.post(
                reverse("accounts:user_delete", args=[self.target.pk])
            ).status_code,
            403,
        )
        self.assertEqual(
            client.post(reverse("operations:network_import")).status_code, 403
        )

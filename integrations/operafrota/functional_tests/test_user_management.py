from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.db.models.deletion import ProtectedError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.user_management import deletion_block_reason, status_block_reason
from audits.models import AuditEvent
from corporate_access.models import CorporateIdentity, MailChallenge
from tracking.models import Episode, Stage, Status
from vehicles.models import Region, Supplier, Vehicle

PASSWORD = "Synthetic-Account-Management-12!"


class UserManagementTests(TestCase):
    def setUp(self):
        self.User = get_user_model()
        self.admin = self.User.objects.create_superuser(
            "Gestão teste #1", "admin.manage.fixture@localiza.com", PASSWORD
        )
        self.target = self.User.objects.create_user(
            "Pessoa teste #2",
            email="person.manage.fixture@localiza.com",
            password=PASSWORD,
            first_name="Pessoa",
            last_name="Sintética",
        )
        self.operator = self.User.objects.create_user(
            "Operador teste #3", email="operator.manage.fixture@localiza.com"
        )
        for user in [self.admin, self.target, self.operator]:
            CorporateIdentity.objects.create(
                user=user, email=user.email, verified_at=timezone.now()
            )
        self.group = Group.objects.create(name="PERFIL_TESTE_A")
        self.second_group = Group.objects.create(name="PERFIL_TESTE_B")
        self.target.groups.set([self.group, self.second_group])
        self.edit_url = reverse("accounts:user_edit", args=[self.target.pk])
        self.delete_url = reverse("accounts:user_delete", args=[self.target.pk])
        self.list_url = reverse("accounts:users")
        self.client.force_login(self.admin)

    def payload(self, user=None, **changes):
        user = user or self.target
        return {
            "username": user.username,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "email": user.email,
            "groups": list(user.groups.values_list("pk", flat=True)),
            "is_active": "on" if user.is_active else "",
            **changes,
        }

    def challenge(self, user):
        return MailChallenge.objects.create(
            user=user,
            email=user.email,
            digest="a" * 64,
            purpose="verify",
            expires_at=timezone.now() + timedelta(minutes=30),
        )

    def test_list_exposes_edit_delete_and_retains_all_group_selections(self):
        response = self.client.get(self.list_url)
        self.assertContains(response, self.edit_url)
        self.assertContains(response, self.delete_url)
        self.assertNotContains(
            response, reverse("accounts:user_delete", args=[self.admin.pk])
        )
        response = self.client.get(self.edit_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {group.pk for group in response.context["form"].initial["groups"]},
            {self.group.pk, self.second_group.pk},
        )
        self.assertNotContains(response, "150 caracteres")

    def test_edit_preserves_password_privileges_identity_and_direct_permissions(self):
        permission = Permission.objects.get(codename="view_episode")
        self.target.user_permissions.add(permission)
        old_hash = self.target.password
        response = self.client.post(
            self.edit_url,
            self.payload(
                username="Equipe Ceará — #2 <Oficina>",
                first_name="João",
                is_superuser="on",
                is_staff="on",
                password="injected",
            ),
        )
        self.assertRedirects(response, self.list_url)
        self.target.refresh_from_db()
        self.assertEqual(self.target.username, "Equipe Ceará — #2 <Oficina>")
        self.assertEqual(self.target.first_name, "João")
        self.assertEqual(self.target.password, old_hash)
        self.assertFalse(self.target.is_staff)
        self.assertFalse(self.target.is_superuser)
        self.assertEqual(set(self.target.groups.all()), {self.group, self.second_group})
        self.assertEqual(list(self.target.user_permissions.all()), [permission])
        self.assertIsNotNone(
            CorporateIdentity.objects.get(user=self.target).verified_at
        )
        event = AuditEvent.objects.get(action="user.update")
        self.assertEqual(event.user, self.admin)
        self.assertNotIn("password", event.after)
        self.assertEqual(event.before["username"], "Pessoa teste #2")
        self.assertContains(self.client.get(self.list_url), "&lt;Oficina&gt;")

    def test_edit_validates_unique_free_text_names_and_localiza_email(self):
        for changes, field in [
            ({"username": self.admin.username.upper()}, "username"),
            ({"email": self.admin.email.upper()}, "email"),
            ({"email": "fixture@gmail.com"}, "email"),
            ({"email": "fixture@sub.localiza.com"}, "email"),
        ]:
            with self.subTest(changes=changes):
                response = self.client.post(self.edit_url, self.payload(**changes))
                self.assertEqual(response.status_code, 200)
                self.assertIn(field, response.context["form"].errors)
        self.target.refresh_from_db()
        self.assertEqual(self.target.email, "person.manage.fixture@localiza.com")

    def test_email_change_revokes_confirmation_old_links_and_existing_access(self):
        challenge = self.challenge(self.target)
        other_session = Client()
        other_session.force_login(self.target)
        response = self.client.post(
            self.edit_url, self.payload(email="NEW.manage.fixture@LOCALIZA.COM")
        )
        self.assertRedirects(response, self.list_url)
        identity = CorporateIdentity.objects.get(user=self.target)
        self.assertEqual(identity.email, "new.manage.fixture@localiza.com")
        self.assertIsNone(identity.verified_at)
        challenge.refresh_from_db()
        self.assertIsNotNone(challenge.used_at)
        response = other_session.get("/")
        self.assertIn("/acesso/entrar/", response.url)
        self.assertNotIn("_auth_user_id", other_session.session)

    def test_deactivation_and_profile_change_do_not_delete_the_account(self):
        other_session = Client()
        other_session.force_login(self.target)
        response = self.client.post(
            self.edit_url, self.payload(is_active="", groups=[self.second_group.pk])
        )
        self.assertRedirects(response, self.list_url)
        self.target.refresh_from_db()
        self.assertFalse(self.target.is_active)
        self.assertEqual(list(self.target.groups.all()), [self.second_group])
        self.assertIn("/acesso/entrar/", other_session.get("/").url)

    def test_delete_requires_confirmation_and_csrf_before_removing_unused_account(self):
        challenge = self.challenge(self.target)
        response = self.client.get(self.delete_url)
        self.assertContains(response, "Confirmar exclusão")
        self.assertTrue(self.User.objects.filter(pk=self.target.pk).exists())
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.admin)
        self.assertEqual(csrf_client.post(self.delete_url).status_code, 403)
        self.assertEqual(
            csrf_client.post(
                self.edit_url, self.payload(first_name="Alterado")
            ).status_code,
            403,
        )
        response = self.client.post(self.delete_url)
        self.assertRedirects(response, self.list_url)
        self.assertFalse(self.User.objects.filter(pk=self.target.pk).exists())
        self.assertFalse(
            CorporateIdentity.objects.filter(user_id=self.target.pk).exists()
        )
        self.assertFalse(MailChallenge.objects.filter(pk=challenge.pk).exists())
        event = AuditEvent.objects.get(action="user.delete")
        self.assertEqual(event.object_id, self.target.pk)
        self.assertEqual(event.before["username"], self.target.username)

    def test_non_admins_and_unverified_users_cannot_reach_edit_or_delete(self):
        self.operator.is_staff = True
        self.operator.save()
        self.operator.user_permissions.set(Permission.objects.all())
        for actor in [self.operator, self.target]:
            self.client.force_login(actor)
            for url in [self.list_url, self.edit_url, self.delete_url]:
                for method in [self.client.get, self.client.post]:
                    self.assertEqual(method(url).status_code, 302)
        self.client.force_login(self.admin)
        CorporateIdentity.objects.filter(user=self.admin).update(verified_at=None)
        self.assertIn("/acesso/entrar/", self.client.post(self.delete_url).url)
        self.assertTrue(self.User.objects.filter(pk=self.target.pk).exists())

    def test_self_deletion_deactivation_and_last_admin_changes_are_blocked(self):
        own_delete = reverse("accounts:user_delete", args=[self.admin.pk])
        for method in [self.client.get, self.client.post]:
            self.assertContains(
                method(own_delete), "não pode excluir sua própria conta"
            )
        own_edit = reverse("accounts:user_edit", args=[self.admin.pk])
        response = self.client.post(own_edit, self.payload(self.admin, is_active=""))
        self.assertIn("is_active", response.context["form"].errors)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)
        self.assertIn(
            "último administrador",
            status_block_reason(self.operator, self.admin, False),
        )
        self.assertIn(
            "último administrador", deletion_block_reason(self.operator, self.admin)
        )

    def test_other_admin_can_be_edited_without_removing_admin_flags(self):
        another = self.User.objects.create_superuser(
            "Outro administrador", "another.manage.fixture@localiza.com", PASSWORD
        )
        response = self.client.post(
            reverse("accounts:user_edit", args=[another.pk]),
            self.payload(another, first_name="Gestor", is_active=""),
        )
        self.assertRedirects(response, self.list_url)
        another.refresh_from_db()
        self.assertFalse(another.is_active)
        self.assertTrue(another.is_superuser)
        self.assertTrue(another.is_staff)
        self.assertTrue(self.User.objects.get(pk=self.admin.pk).is_active)

    def test_linked_and_archived_business_records_block_delete_but_allow_deactivation(
        self,
    ):
        region = Region.objects.create(name="Região teste contas", code="CONTAS")
        stage = Stage.objects.create(name="Etapa teste contas")
        status = Status.objects.create(name="Situação teste contas", stage=stage)
        episode = Episode.all_objects.create(
            vehicle=Vehicle.objects.create(plate="ABC1D23", segment="GF"),
            region=region,
            stage=stage,
            status=status,
            entry_at=timezone.now(),
            created_by=self.target,
            is_deleted=True,
        )
        for method in [self.client.get, self.client.post]:
            response = method(self.delete_url)
            self.assertContains(response, "histórico ou carteira vinculada")
            self.assertNotContains(response, "Confirmar exclusão")
        self.assertTrue(Episode.all_objects.filter(pk=episode.pk).exists())
        self.assertTrue(self.User.objects.filter(pk=self.target.pk).exists())
        response = self.client.post(self.edit_url, self.payload(is_active=""))
        self.assertRedirects(response, self.list_url)
        episode.refresh_from_db()
        self.assertEqual(episode.created_by_id, self.target.pk)
        supplier = Supplier.all_objects.create(
            tax_id="12345678000111",
            legal_name="Teste",
            display_name="Teste",
            owner=self.operator,
            is_deleted=True,
        )
        self.assertTrue(deletion_block_reason(self.admin, self.operator))
        supplier.refresh_from_db()
        self.assertEqual(supplier.owner_id, self.operator.pk)

    def test_protected_relation_race_rolls_back_audit_and_reports_actionable_error(
        self,
    ):
        with patch.object(
            self.User, "delete", side_effect=ProtectedError("linked", [])
        ):
            response = self.client.post(self.delete_url)
        self.assertContains(response, "Desative o acesso em Editar")
        self.assertTrue(self.User.objects.filter(pk=self.target.pk).exists())
        self.assertFalse(AuditEvent.objects.filter(action="user.delete").exists())

    def test_missing_accounts_return_404_and_get_never_changes_status(self):
        self.assertEqual(
            self.client.get(reverse("accounts:user_edit", args=[99999])).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(reverse("accounts:user_delete", args=[99999])).status_code,
            404,
        )
        toggle = reverse("accounts:user_toggle", args=[self.target.pk])
        self.assertEqual(self.client.get(toggle).status_code, 405)
        self.target.refresh_from_db()
        self.assertTrue(self.target.is_active)

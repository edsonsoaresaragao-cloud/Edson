from datetime import timedelta
import re
from unittest.mock import patch

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.core import mail
from django.db import IntegrityError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.user_management import deletion_block_reason, status_block_reason
from accounts.models import UserProfile
from accounts.access import visible_episodes, visible_suppliers
from audits.models import AuditEvent
from corporate_access.models import CorporateIdentity, MailChallenge
from corporate_access.security import is_verified
from corporate_access.views import digest
from imports_app.models import ImportJob
from suppliers.models import SupplierVisit
from tracking.models import Episode, Stage, Status, Update, UpdatePhoto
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

    def test_delete_requires_confirmation_and_csrf_and_archives_the_access(self):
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
        self.assertFalse(self.User.objects.get(pk=self.target.pk).is_active)
        self.assertIsNotNone(
            UserProfile.objects.get(user=self.target).access_deleted_at
        )
        identity = CorporateIdentity.objects.get(user_id=self.target.pk)
        self.assertIsNone(identity.verified_at)
        self.assertNotEqual(identity.email, self.target.email)
        challenge.refresh_from_db()
        self.assertIsNotNone(challenge.used_at)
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
            "administrador são protegidas",
            deletion_block_reason(self.operator, self.admin),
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

    def test_linked_and_archived_business_records_are_preserved_when_access_is_deleted(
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
        response = self.client.get(self.delete_url)
        self.assertContains(response, "Confirmar exclusão")
        self.assertContains(response, "históricos, visitas e registros de autoria")
        response = self.client.post(self.delete_url)
        self.assertRedirects(response, self.list_url)
        self.assertTrue(Episode.all_objects.filter(pk=episode.pk).exists())
        self.assertTrue(self.User.objects.filter(pk=self.target.pk).exists())
        self.assertEqual(
            self.client.post(self.edit_url, self.payload()).status_code, 404
        )
        episode.refresh_from_db()
        self.assertEqual(episode.created_by_id, self.target.pk)
        supplier = Supplier.all_objects.create(
            tax_id="12345678000111",
            legal_name="Teste",
            display_name="Teste",
            owner=self.operator,
            is_deleted=True,
        )
        self.assertEqual(deletion_block_reason(self.admin, self.operator), "")
        supplier.refresh_from_db()
        self.assertEqual(supplier.owner_id, self.operator.pk)

    def test_failure_rolls_back_account_identity_links_groups_and_audit(
        self,
    ):
        challenge = self.challenge(self.target)
        before = (self.target.username, self.target.email, self.target.password)
        with patch(
            "accounts.user_management.AuditEvent.log",
            side_effect=IntegrityError("synthetic failure"),
        ):
            response = self.client.post(self.delete_url)
        self.assertContains(response, "Nenhuma alteração foi aplicada")
        self.target.refresh_from_db()
        self.assertEqual(
            (self.target.username, self.target.email, self.target.password), before
        )
        self.assertTrue(self.target.is_active)
        self.assertEqual(set(self.target.groups.all()), {self.group, self.second_group})
        self.assertFalse(UserProfile.objects.filter(user=self.target).exists())
        self.assertEqual(
            CorporateIdentity.objects.get(user=self.target).email, before[1]
        )
        self.assertIsNotNone(
            CorporateIdentity.objects.get(user=self.target).verified_at
        )
        challenge.refresh_from_db()
        self.assertIsNone(challenge.used_at)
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

    def create_payload(self, **changes):
        return {
            "username": self.target.username,
            "first_name": self.target.first_name,
            "last_name": self.target.last_name,
            "email": self.target.email,
            "group": self.group.pk,
            "password1": PASSWORD,
            "password2": PASSWORD,
            **changes,
        }

    def test_deletion_releases_same_email_and_username_for_a_distinct_unverified_account(
        self,
    ):
        original_email, original_username = self.target.email, self.target.username
        permission = Permission.objects.get(codename="view_all_episodes")
        self.target.user_permissions.add(permission)
        self.assertRedirects(self.client.post(self.delete_url), self.list_url)
        response = self.client.post(
            reverse("accounts:user_create"), self.create_payload()
        )
        self.assertRedirects(response, self.list_url)
        recreated = self.User.objects.get(email=original_email)
        self.assertNotEqual(recreated.pk, self.target.pk)
        self.assertEqual(recreated.username, original_username)
        self.assertFalse(recreated.is_staff)
        self.assertFalse(recreated.is_superuser)
        self.assertFalse(is_verified(recreated))
        self.assertEqual(list(recreated.groups.all()), [self.group])
        self.assertFalse(recreated.user_permissions.exists())
        self.assertFalse(CorporateIdentity.objects.filter(user=recreated).exists())
        self.target.refresh_from_db()
        self.assertFalse(self.target.is_active)
        self.assertFalse(self.target.has_usable_password())
        self.assertFalse(self.target.groups.exists())
        self.assertFalse(self.target.user_permissions.exists())
        self.assertEqual(self.target.email, "")
        listed = self.client.get(self.list_url)
        self.assertContains(listed, reverse("accounts:user_edit", args=[recreated.pk]))
        self.assertNotContains(listed, self.edit_url)
        self.assertNotContains(listed, self.target.username)
        event = AuditEvent.objects.get(action="user.delete")
        self.assertEqual(event.before["email"], original_email)
        self.assertEqual(event.user_id, self.admin.pk)
        self.assertTrue(event.after["history_preserved"])
        self.assertNotIn("password", event.before)
        self.assertNotIn("password", event.after)

    def test_old_session_and_mail_links_cannot_access_the_recreated_account(self):
        session = Client()
        session.force_login(self.target)
        tokens = {"verify": "v" * 43, "reset": "r" * 43}
        for purpose, token in tokens.items():
            MailChallenge.objects.create(
                user=self.target,
                email=self.target.email,
                purpose=purpose,
                digest=digest(token),
                expires_at=timezone.now() + timedelta(minutes=30),
            )
        self.client.post(self.delete_url)
        self.client.post(reverse("accounts:user_create"), self.create_payload())
        for purpose, token in tokens.items():
            url = reverse("corporate_access:" + purpose, args=[token])
            self.assertEqual(Client().get(url).status_code, 410)
            self.assertEqual(Client().post(url).status_code, 410)
        denied = session.get("/")
        self.assertIn("/acesso/entrar/", denied.url)
        self.assertFalse(denied.wsgi_request.user.is_authenticated)
        recreated = self.User.objects.get(email=self.target.email)
        login = Client()
        response = login.post(
            reverse("corporate_access:login"),
            {"email": recreated.email, "password": PASSWORD},
        )
        self.assertContains(response, "Confirme seu e-mail")
        self.assertFalse(is_verified(recreated))
        self.assertNotIn("_auth_user_id", login.session)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [recreated.email])
        token = re.search(
            r"/confirmar/([A-Za-z0-9_-]{43})/", mail.outbox[0].body
        ).group(1)
        self.assertNotIn(token, tokens.values())
        self.assertEqual(
            login.post(reverse("corporate_access:verify", args=[token])).status_code,
            200,
        )
        self.assertTrue(is_verified(recreated))
        self.assertIn("/acesso/entrar/", session.get("/").url)

    def test_public_registration_can_reuse_the_deleted_email_without_restoring_old_permissions(
        self,
    ):
        self.client.post(self.delete_url)
        visitor = Client()
        response = visitor.post(
            reverse("corporate_access:register"),
            {
                "name": "Pessoa Recriada",
                "email": self.target.email.upper(),
                "password": PASSWORD,
                "password_repeat": PASSWORD,
            },
        )
        self.assertContains(response, "Confirme seu e-mail")
        recreated = self.User.objects.get(email=self.target.email)
        self.assertNotEqual(recreated.pk, self.target.pk)
        self.assertFalse(recreated.groups.exists())
        self.assertFalse(recreated.user_permissions.exists())
        self.assertFalse(is_verified(recreated))
        self.assertEqual(len(mail.outbox), 1)

    def test_preserves_authorship_visits_photos_imports_audit_and_portfolio_without_reassigning(
        self,
    ):
        region = Region.objects.create(code="DELETE", name="Região sintética")
        supplier = Supplier.all_objects.create(
            tax_id="12345678000199",
            legal_name="Oficina sintética",
            display_name="Oficina sintética",
            region=region,
            owner=self.target,
            owner_manual=True,
        )
        stage = Stage.objects.create(name="Etapa exclusão")
        status = Status.objects.create(name="Status exclusão", stage=stage)
        episode = Episode.objects.create(
            vehicle=Vehicle.objects.create(plate="DEL1A23", segment="GF"),
            service_order="SS-DELETE",
            region=region,
            supplier=supplier,
            stage=stage,
            status=status,
            created_by=self.target,
            assigned_to=self.target,
            entry_at=timezone.now(),
        )
        update = Update.objects.create(
            episode=episode,
            author=self.target,
            comment="Histórico preservado",
            assignee_before=self.target,
            assignee_after=self.target,
        )
        photo = UpdatePhoto.objects.create(
            update=update, uploaded_by=self.target, image="synthetic/deleted-access.jpg"
        )
        visit = SupplierVisit.objects.create(
            supplier=supplier, visited_by=self.target, visited_at=timezone.localdate()
        )
        job = ImportJob.objects.create(
            user=self.target,
            original_name="synthetic.xlsx",
            stored_file="synthetic/deleted-access.xlsx",
        )
        audit = AuditEvent.log(self.target, "synthetic.before", episode)
        log = LogEntry.objects.create(
            user=self.target,
            content_type=ContentType.objects.get_for_model(supplier),
            object_id=str(supplier.pk),
            object_repr="Oficina sintética",
            action_flag=2,
        )
        records = [supplier, episode, update, photo, visit, job, audit, log]
        before = [
            record.__class__.objects.values().get(pk=record.pk) for record in records
        ]
        self.assertRedirects(self.client.post(self.delete_url), self.list_url)
        for record, previous in zip(records, before):
            self.assertEqual(
                record.__class__.objects.values().get(pk=record.pk), previous
            )
        self.target.refresh_from_db()
        self.assertEqual(update.author.get_full_name(), "Pessoa Sintética")
        self.assertFalse(self.target.is_active)
        self.client.post(
            reverse("accounts:user_create"),
            self.create_payload(
                email="person.manage.fixture@localiza.com", username="Pessoa teste #2"
            ),
        )
        recreated = self.User.objects.get(email="person.manage.fixture@localiza.com")
        recreated.user_permissions.add(Permission.objects.get(codename="view_episode"))
        self.assertFalse(visible_episodes(recreated).exists())
        self.assertFalse(visible_suppliers(recreated).exists())
        self.assertEqual(Supplier.objects.get(pk=supplier.pk).owner_id, self.target.pk)

    def test_deleted_accounts_cannot_be_edited_reactivated_or_deleted_again_by_old_urls(
        self,
    ):
        self.client.post(self.delete_url)
        for route in ("user_edit", "user_delete", "user_toggle"):
            url = reverse("accounts:" + route, args=[self.target.pk])
            self.assertEqual(self.client.post(url, self.payload()).status_code, 404)
        self.assertEqual(self.client.get(self.edit_url).status_code, 404)
        self.assertEqual(self.client.get(self.delete_url).status_code, 404)
        self.assertEqual(AuditEvent.objects.filter(action="user.delete").count(), 1)

    def test_active_and_inactive_administrator_profiles_and_superusers_stay_protected(
        self,
    ):
        group, _ = Group.objects.get_or_create(name="ADMINISTRADOR")
        for active in (True, False):
            self.target.is_active = active
            self.target.save()
            self.target.groups.add(group)
            for method in (self.client.get, self.client.post):
                self.assertContains(
                    method(self.delete_url), "Contas de administrador são protegidas"
                )
            self.assertNotContains(self.client.get(self.list_url), self.delete_url)
        other = self.User.objects.create_superuser(
            "Outro admin protegido", "protected.delete.fixture@localiza.com", PASSWORD
        )
        self.assertContains(
            self.client.post(reverse("accounts:user_delete", args=[other.pk])),
            "Contas de administrador são protegidas",
        )
        self.assertFalse(
            UserProfile.objects.filter(access_deleted_at__isnull=False).exists()
        )
        self.assertFalse(AuditEvent.objects.filter(action="user.delete").exists())

    def test_deactivation_keeps_email_reserved_while_deleted_username_only_history_remains_readable(
        self,
    ):
        self.client.post(self.edit_url, self.payload(is_active=""))
        response = self.client.post(
            reverse("accounts:user_create"), self.create_payload()
        )
        self.assertIn("email", response.context["form"].errors)
        self.assertFalse(
            UserProfile.objects.filter(access_deleted_at__isnull=False).exists()
        )
        self.target.first_name = self.target.last_name = ""
        self.target.save()
        username = self.target.username
        self.client.post(self.delete_url)
        self.target.refresh_from_db()
        self.assertEqual(self.target.get_full_name(), username)

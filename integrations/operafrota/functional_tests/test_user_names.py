from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.forms.models import model_to_dict
from django.test import TestCase
from django.utils import timezone

from corporate_access.models import CorporateIdentity

PASSWORD = "Synthetic-User-Name-Access-12!"


class FreeTextUserNameTests(TestCase):
    def setUp(self):
        self.User = get_user_model()
        self.owner = self.User.objects.create_superuser(
            "owner_name_fixture", "owner.names.fixture@localiza.com", PASSWORD
        )
        CorporateIdentity.objects.create(
            user=self.owner, email=self.owner.email, verified_at=timezone.now()
        )
        self.group = Group.objects.create(name="RESPONSAVEL_OPERADOR_FIXTURE")
        self.client.force_login(self.owner)

    def payload(self, username, email="new.names.fixture@localiza.com"):
        return {
            "username": username,
            "first_name": "Pessoa",
            "last_name": "Sintética",
            "email": email,
            "group": self.group.pk,
            "password1": PASSWORD,
            "password2": PASSWORD,
        }

    def test_create_accepts_spaces_accents_and_symbols_without_the_restrictive_hint(
        self,
    ):
        response = self.client.get("/contas/usuarios/novo/")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "150 caracteres")
        username = "João da Silva — NDE #1 (Ceará) & Oficina"
        response = self.client.post("/contas/usuarios/novo/", self.payload(username))
        self.assertEqual(response.status_code, 302)
        user = self.User.objects.get(username=username)
        self.assertTrue(user.check_password(PASSWORD))
        self.assertFalse(user.is_superuser)
        self.assertFalse(user.is_staff)
        self.assertEqual(list(user.groups.all()), [self.group])
        self.assertFalse(
            CorporateIdentity.objects.filter(
                user=user, verified_at__isnull=False
            ).exists()
        )

    def test_duplicate_names_remain_blocked_after_case_and_unicode_normalization(self):
        self.User.objects.create_user(
            "Joao #1", email="existing.names.fixture@localiza.com"
        )
        for value in ["Joao #1", "JOAO #1", "Ｊｏａｏ #1"]:
            with self.subTest(kind=value):
                response = self.client.post(
                    "/contas/usuarios/novo/", self.payload(value)
                )
                self.assertEqual(response.status_code, 200)
                self.assertIn("username", response.context["form"].errors)
        self.assertEqual(self.User.objects.count(), 2)

    def test_native_admin_can_edit_free_text_names_and_retains_uniqueness(self):
        user = self.User.objects.create_user(
            "Equipe NDE — #1", email="native.names.fixture@localiza.com"
        )
        model_admin = admin.site._registry[self.User]
        data = model_to_dict(user)
        data["username"] = "Equipe NDE: Ceará / Oficina #2"
        form = model_admin.form(data=data, instance=user)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        user.refresh_from_db()
        self.assertEqual(user.username, data["username"])
        data["username"] = self.owner.username
        form = model_admin.form(data=data, instance=user)
        self.assertFalse(form.is_valid())
        self.assertIn("username", form.errors)

    def test_text_is_escaped_and_corporate_email_is_still_required(self):
        value = "Equipe <NDE> & Oficina #1"
        response = self.client.post("/contas/usuarios/novo/", self.payload(value))
        self.assertEqual(response.status_code, 302)
        response = self.client.get("/contas/usuarios/")
        self.assertContains(response, "Equipe &lt;NDE&gt; &amp; Oficina #1")
        self.assertNotContains(response, "<NDE>")
        response = self.client.post(
            "/contas/usuarios/novo/", self.payload("Outro Nome #2", "fixture@gmail.com")
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("email", response.context["form"].errors)

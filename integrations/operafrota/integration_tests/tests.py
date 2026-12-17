import re
import logging
from datetime import timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core import mail
from django.core.exceptions import ValidationError
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from corporate_access.models import CorporateIdentity, MailChallenge
from corporate_access.security import corporate_email
from corporate_access.logging import RedactAccessLinks

PASSWORD = "Teste-Opera-Frota-12!"


class CorporateAccessTests(TestCase):
    def user(self, verified=False, email="pessoa@localiza.com", privileged=False):
        user = get_user_model().objects.create_user(
            "fixture", email=email, password=PASSWORD
        )
        if verified:
            CorporateIdentity.objects.create(
                user=user, email=email, verified_at=timezone.now()
            )
        if privileged:
            user.user_permissions.add(Permission.objects.get(codename="view_user"))
        return user

    def sign_in(self, email="pessoa@localiza.com", password=PASSWORD):
        return self.client.post(
            "/acesso/entrar/", {"email": email, "password": password}
        )

    def token(self):
        return re.search(
            r"/(confirmar|redefinir)/([A-Za-z0-9_-]{43})/", mail.outbox[-1].body
        ).group(2)

    def test_exact_corporate_domain(self):
        self.assertEqual(
            corporate_email(" Pessoa@LOCALIZA.COM "), "pessoa@localiza.com"
        )
        for email in [
            "pessoa@gmail.com",
            "pessoa@localiza.com.evil.test",
            "pessoa@sub.localiza.com",
            "pessoa@localiza.com.",
            "pessoa@locаliza.com",
            "pessoa@@localiza.com",
        ]:
            with self.subTest(email=email), self.assertRaises(ValidationError):
                corporate_email(email)

    def test_all_business_routes_require_login_and_api_files_return_401(self):
        for path in [
            "/",
            "/admin/",
            "/accounts/login/",
            "/acesso/carteira/",
            "/static/carteira/",
        ]:
            with self.subTest(path=path):
                self.assertRedirects(
                    self.client.get(path),
                    "/acesso/entrar/",
                    fetch_redirect_response=False,
                )
        for path in ["/api/episodios/", "/media/anexo.jpg"]:
            self.assertEqual(self.client.get(path).status_code, 401)

    def test_register_invalid_domain_does_not_create_user_or_mail(self):
        response = self.client.post(
            "/acesso/cadastro/",
            {
                "name": "Pessoa Teste",
                "email": "pessoa@gmail.com",
                "password": PASSWORD,
                "password_repeat": PASSWORD,
            },
        )
        self.assertContains(response, "@localiza.com")
        self.assertFalse(get_user_model().objects.exists())
        self.assertEqual(len(mail.outbox), 0)

    def test_registration_confirmation_login_and_existing_permissions(self):
        response = self.client.post(
            "/acesso/cadastro/",
            {
                "name": "Pessoa Teste",
                "email": "Pessoa@LOCALIZA.COM",
                "password": PASSWORD,
                "password_repeat": PASSWORD,
            },
        )
        self.assertContains(response, "Confirme seu e-mail")
        user = get_user_model().objects.get()
        self.assertEqual(user.email, "pessoa@localiza.com")
        self.assertNotEqual(user.password, PASSWORD)
        self.assertFalse(user.is_staff or user.is_superuser)
        self.assertEqual(user.user_permissions.count(), 0)
        self.assertNotIn("_auth_user_id", self.client.session)
        token = self.token()
        self.assertNotEqual(MailChallenge.objects.get().digest, token)
        url = f"/acesso/confirmar/{token}/"
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertIsNone(CorporateIdentity.objects.get().verified_at)
        self.assertEqual(self.client.post(url).status_code, 200)
        self.assertEqual(self.client.post(url).status_code, 410)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertRedirects(self.sign_in(), "/", fetch_redirect_response=False)
        self.assertEqual(self.client.get("/").status_code, 403)
        user.user_permissions.add(Permission.objects.get(codename="view_user"))
        self.assertContains(self.client.get("/"), "Carteira de teste sintética")

    def test_unverified_existing_account_requires_mail_even_when_authenticated(self):
        user = self.user()
        self.client.force_login(user)
        self.assertEqual(self.client.get("/").status_code, 302)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertContains(self.sign_in(), "Confirme seu e-mail")
        self.assertEqual(len(mail.outbox), 1)
        self.assertNotIn("_auth_user_id", self.client.session)

    @override_settings(EMAIL_HOST="")
    def test_smtp_unconfigured_fails_closed(self):
        self.user()
        self.assertEqual(self.sign_in().status_code, 503)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(MailChallenge.objects.count(), 0)

    def test_expired_and_wrong_purpose_tokens_do_not_confirm(self):
        self.user()
        self.sign_in()
        token = self.token()
        self.assertEqual(
            self.client.get(f"/acesso/redefinir/{token}/").status_code, 410
        )
        MailChallenge.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(
            self.client.post(f"/acesso/confirmar/{token}/").status_code, 410
        )
        self.assertFalse(
            CorporateIdentity.objects.filter(verified_at__isnull=False).exists()
        )

    def test_verified_identity_does_not_survive_email_change_or_deactivation(self):
        user = self.user(verified=True, privileged=True)
        self.sign_in()
        self.assertEqual(self.client.get("/").status_code, 200)
        user.email = "outro@localiza.com"
        user.save()
        self.assertEqual(self.client.get("/").status_code, 302)
        user.email = "pessoa@localiza.com"
        user.is_active = False
        user.save()
        self.assertEqual(self.sign_in().status_code, 401)

    def test_no_domain_bypass_through_existing_sessions_or_password_reset(self):
        user = self.user(email="pessoa@example.test", privileged=True)
        self.client.force_login(user)
        self.assertEqual(self.client.get("/admin/").status_code, 302)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(
            self.client.post("/acesso/recuperar/", {"email": user.email}).status_code,
            200,
        )
        self.assertEqual(len(mail.outbox), 0)

    def test_password_reset_is_one_use_and_invalidates_an_existing_session(self):
        self.user(verified=True, privileged=True)
        self.sign_in()
        other = Client()
        other.post(
            "/acesso/entrar/", {"email": "pessoa@localiza.com", "password": PASSWORD}
        )
        self.client.post("/acesso/recuperar/", {"email": "pessoa@localiza.com"})
        token = self.token()
        url = f"/acesso/redefinir/{token}/"
        self.assertEqual(self.client.get(url).status_code, 200)
        new_password = "Nova-Senha-OperaFrota-55!"
        self.assertEqual(
            self.client.post(
                url, {"password": new_password, "password_repeat": new_password}
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                url, {"password": PASSWORD, "password_repeat": PASSWORD}
            ).status_code,
            410,
        )
        self.assertEqual(other.get("/").status_code, 302)
        self.assertEqual(self.sign_in(password=PASSWORD).status_code, 401)
        self.assertEqual(self.sign_in(password=new_password).status_code, 302)

    def test_register_does_not_change_or_duplicate_existing_account(self):
        original = self.user(verified=True)
        self.client.post(
            "/acesso/cadastro/",
            {
                "name": "Outra pessoa",
                "email": original.email,
                "password": "Outra-Senha-Valida-11!",
                "password_repeat": "Outra-Senha-Valida-11!",
            },
        )
        original.refresh_from_db()
        self.assertEqual(get_user_model().objects.count(), 1)
        self.assertTrue(original.check_password(PASSWORD))

    def test_csrf_is_required_for_passwords_confirmation_and_logout(self):
        client = Client(enforce_csrf_checks=True)
        for path in [
            "/acesso/entrar/",
            "/acesso/cadastro/",
            "/acesso/recuperar/",
            "/acesso/sair/",
            "/acesso/confirmar/" + "a" * 43 + "/",
        ]:
            with self.subTest(path=path):
                self.assertEqual(client.post(path, {}).status_code, 403)

    def test_rate_limit_is_persisted_and_shared_across_clients(self):
        self.user(verified=True)
        for _ in range(8):
            self.assertEqual(self.sign_in(password="wrong").status_code, 401)
        other = Client()
        response = other.post(
            "/acesso/entrar/", {"email": "pessoa@localiza.com", "password": PASSWORD}
        )
        self.assertEqual(response.status_code, 429)
        self.assertNotIn("_auth_user_id", other.session)

    @patch("corporate_access.views.send_mail", side_effect=OSError("Mail unavailable"))
    def test_mail_failure_does_not_issue_access_or_leave_a_valid_link(self, _):
        self.user()
        self.assertEqual(self.sign_in().status_code, 503)
        self.assertEqual(MailChallenge.objects.count(), 0)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_responses_cannot_be_cached_or_indexed_and_logout_requires_post(self):
        response = self.client.get("/acesso/entrar/")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIn("noindex", response["X-Robots-Tag"])
        self.assertEqual(response["Referrer-Policy"], "strict-origin")
        self.assertEqual(self.client.get("/acesso/sair/").status_code, 405)
        self.assertEqual(self.client.get("/healthz").status_code, 200)

    def test_access_tokens_are_redacted_from_request_logs(self):
        token = "a" * 43
        record = logging.LogRecord(
            "django.request",
            logging.WARNING,
            "test",
            1,
            "Gone: %s",
            ("/operafrota/acesso/confirmar/" + token + "/",),
            None,
        )
        RedactAccessLinks().filter(record)
        self.assertNotIn(token, record.getMessage())
        self.assertIn("[link-privado]", record.getMessage())

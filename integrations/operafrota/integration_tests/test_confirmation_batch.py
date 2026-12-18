from contextlib import redirect_stdout
from datetime import timedelta
from io import StringIO
from pathlib import Path
import hashlib
import runpy
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import get_script_prefix, set_script_prefix
from django.utils import timezone

from corporate_access.models import AccessThrottle, CorporateIdentity, MailChallenge
from corporate_access.security import is_verified


@override_settings(
    ALLOWED_HOSTS=["edson-oficina.tech"], FORCE_SCRIPT_NAME="/operafrota"
)
class ConfirmationBatchTests(TestCase):
    def setUp(self):
        self.addCleanup(set_script_prefix, get_script_prefix())
        script = (
            Path(__file__).resolve().parents[3]
            / "scripts/send-operafrota-confirmations.py"
        )
        self.main = runpy.run_path(str(script))["main"]
        self.User = get_user_model()

    def user(self, name, **kwargs):
        return self.User.objects.create_user(
            name, email=name + ".fixture@localiza.com", **kwargs
        )

    def run_batch(self):
        output = StringIO()
        with patch.dict(
            "os.environ", {"DOMAIN": "edson-oficina.tech"}
        ), redirect_stdout(output):
            code = self.main()
        return code, output.getvalue()

    def test_sends_individual_links_only_to_unique_active_pending_corporate_users(self):
        pending = self.user("pending")
        confirmed = self.user("confirmed")
        CorporateIdentity.objects.create(
            user=confirmed, email=confirmed.email, verified_at=timezone.now()
        )
        self.user("inactive", is_active=False)
        self.User.objects.create_user("outside", email="fixture@example.invalid")
        self.user("duplicate")
        self.User.objects.create_user(
            "duplicate_inactive",
            email="DUPLICATE.fixture@localiza.com",
            is_active=False,
        )
        before = list(self.User.objects.order_by("pk").values())
        code, output = self.run_batch()
        self.assertEqual(code, 0)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, [pending.email])
        self.assertIn(
            "https://edson-oficina.tech/operafrota/acesso/confirmar/", message.body
        )
        token = message.body.split("/confirmar/")[1].split("/")[0]
        self.assertNotIn(token, output)
        self.assertFalse(is_verified(pending))
        self.assertEqual(before, list(self.User.objects.order_by("pk").values()))
        self.assertIn("E-mail duplicado", output)

    def test_repeating_batch_keeps_existing_valid_links_and_current_email_confirmation(
        self,
    ):
        user = self.user("repeat")
        self.run_batch()
        challenge = MailChallenge.objects.get(user=user)
        code, output = self.run_batch()
        self.assertEqual(code, 0)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(MailChallenge.objects.filter(user=user).count(), 1)
        self.assertIn("links ainda válidos: 1", output)
        challenge.refresh_from_db()
        self.assertIsNone(challenge.used_at)
        self.assertFalse(is_verified(user))

    def test_existing_send_limit_is_preserved_and_never_contacted_users_go_first(self):
        old = self.user("older")
        MailChallenge.objects.create(
            user=old,
            email=old.email,
            digest="a" * 64,
            purpose="verify",
            expires_at=timezone.now() - timedelta(minutes=5),
        )
        fresh = self.user("fresh")
        self.user("fresh_second")
        key = "mail:global:" + hashlib.sha256(b"all").hexdigest()
        AccessThrottle.objects.create(
            key=key, attempts=39, expires_at=timezone.now() + timedelta(hours=1)
        )
        code, output = self.run_batch()
        self.assertEqual(code, 0)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [fresh.email])
        self.assertIn("Limite de envio atingido", output)
        self.assertEqual(MailChallenge.objects.filter(user=old).count(), 1)
        self.assertFalse(is_verified(fresh))

    @override_settings(EMAIL_HOST="")
    def test_missing_smtp_does_not_create_links_or_change_throttles(self):
        self.user("no_smtp")
        code, output = self.run_batch()
        self.assertEqual(code, 1)
        self.assertIn("Envio indisponível", output)
        self.assertFalse(MailChallenge.objects.exists())
        self.assertFalse(AccessThrottle.objects.exists())

    def test_smtp_failure_stops_batch_without_exposing_credentials_or_confirming_users(
        self,
    ):
        user = self.user("failure")
        with patch(
            "corporate_access.views.send_mail",
            side_effect=RuntimeError("SECRET-FIXTURE"),
        ):
            code, output = self.run_batch()
        self.assertEqual(code, 1)
        self.assertIn("Envio interrompido: RuntimeError", output)
        self.assertNotIn("SECRET-FIXTURE", output)
        self.assertFalse(MailChallenge.objects.exists())
        self.assertFalse(is_verified(user))

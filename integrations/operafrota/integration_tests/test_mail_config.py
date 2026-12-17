import importlib.util
from io import StringIO
from pathlib import Path
import os
import smtplib
import ssl
import subprocess
import sys
import tempfile
from unittest import TestCase
from unittest.mock import MagicMock, patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings
from corporate_access.mail_config import ENV_KEY, decode_config, encode_config

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location(
    "configure_mail", ROOT / "scripts/configure-operafrota-mail.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def fixture_config():
    return {
        "host": "smtp.gmail.com",
        "port": 587,
        "user": "fixture@gmail.com",
        "sender": "fixture@gmail.com",
        "password": "synthetic-$literal${NAME}'\"\\end\\🙂",
    }


class MailConfigurationTests(TestCase):
    def test_secret_round_trip_preserves_quotes_dollars_unicode_and_spaces(self):
        config = fixture_config()
        config["password"] = " " + config["password"] + " "
        encoded = encode_config(config)
        self.assertEqual(decode_config(encoded), config)
        self.assertNotIn("$", encoded)
        self.assertNotIn("'", encoded)
        self.assertNotIn("\n", encoded)

    def test_invalid_configuration_is_rejected_without_exposing_input(self):
        config = fixture_config()
        for name, value in [
            ("password", "synthetic-secret\nline"),
            ("port", True),
            ("port", 0),
            ("sender", "fixture@gmail.com\r\nBcc: other@example.test"),
            ("host", "https://smtp.gmail.com"),
        ]:
            with self.subTest(name=name, value_type=type(value).__name__):
                candidate = {**config, name: value}
                with self.assertRaises(ValueError) as error:
                    encode_config(candidate)
                self.assertNotIn(config["password"], str(error.exception))
                self.assertNotIn(str(value), str(error.exception))
        for encoded in ["synthetic-secret-invalid", "bm90LWpzb24=", "e30="]:
            with self.assertRaisesRegex(
                ValueError, "Configuração privada de e-mail inválida"
            ) as error:
                decode_config(encoded)
            self.assertNotIn(encoded, str(error.exception))

    def private_root(self, root):
        state = root / ".cache/hostinger"
        state.mkdir(parents=True)
        initial = "OPERAFROTA_SECRET_KEY=synthetic-preserved-key\nOPERAFROTA_SOURCE_DIR='synthetic-source'\n"
        private = state / "operafrota.env"
        private.write_text(initial)
        private.chmod(0o600)
        portal = root / ".env"
        portal.write_text(
            "SMTP_HOST=portal-mail-fixture.invalid\nSMTP_PASSWORD=synthetic-portal-preserved\n"
        )
        data = state / "operafrota-data"
        data.mkdir()
        (data / "db.sqlite3").write_bytes(b"synthetic-database-marker")
        return state, private, portal, initial

    def test_private_update_preserves_keys_portal_configuration_database_and_backup(
        self,
    ):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state, private, portal, initial = self.private_root(root)
            portal_before = portal.read_bytes()
            module.save_config(fixture_config(), root=root)
            module.save_config(fixture_config(), root=root)
            lines = private.read_text().splitlines()
            self.assertEqual(sum(line.startswith(ENV_KEY + "=") for line in lines), 1)
            self.assertIn(initial.strip(), private.read_text())
            self.assertEqual(
                decode_config(
                    next(
                        line.split("=", 1)[1]
                        for line in lines
                        if line.startswith(ENV_KEY + "=")
                    )
                ),
                fixture_config(),
            )
            self.assertEqual(private.stat().st_mode & 0o777, 0o600)
            backups = sorted((state / "mail-config-backups").glob("*.env"))
            self.assertEqual(len(backups), 2)
            self.assertEqual(backups[0].read_text(), initial)
            self.assertTrue(all(p.stat().st_mode & 0o777 == 0o600 for p in backups))
            self.assertEqual(portal.read_bytes(), portal_before)
            self.assertEqual(
                (state / "operafrota-data/db.sqlite3").read_bytes(),
                b"synthetic-database-marker",
            )

    def test_failed_atomic_replace_keeps_the_previous_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state, private, _, initial = self.private_root(root)
            with patch.object(
                module.os, "replace", side_effect=OSError("synthetic write failure")
            ):
                with self.assertRaises(OSError):
                    module.save_config(fixture_config(), root=root)
            self.assertEqual(private.read_text(), initial)
            self.assertFalse(list(state.glob(".operafrota-mail-*")))

    def test_interactive_gmail_removes_app_password_group_spaces_without_printing_it(
        self,
    ):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _, private, _, _ = self.private_root(root)
            output = StringIO()
            with patch.object(module, "ROOT", root), patch.object(
                module.sys.stdin, "isatty", return_value=True
            ), patch(
                "builtins.input", side_effect=["1", "fixture@gmail.com", ""]
            ), patch.object(
                module,
                "getpass",
                return_value="abcd efgh ijkl mnop",
            ) as password_prompt, patch(
                "sys.stdout", output
            ):
                module.configure()
            password_prompt.assert_called_once()
            encoded = next(
                line.split("=", 1)[1]
                for line in private.read_text().splitlines()
                if line.startswith(ENV_KEY + "=")
            )
            self.assertEqual(decode_config(encoded)["password"], "abcdefghijklmnop")
            self.assertNotIn("abcdefghijklmnop", output.getvalue())
            self.assertNotIn("abcd efgh ijkl mnop", output.getvalue())
            self.assertIn("senha de app", output.getvalue())

    def test_password_mismatch_and_missing_installation_leave_no_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _, private, _, initial = self.private_root(root)
            with patch.object(module, "ROOT", root), patch.object(
                module.sys.stdin, "isatty", return_value=True
            ), patch(
                "builtins.input", side_effect=["2", "fixture@example.test", ""]
            ), patch.object(
                module,
                "getpass",
                side_effect=["first-synthetic", "different-synthetic"],
            ), patch(
                "sys.stdout", StringIO()
            ):
                with self.assertRaisesRegex(ValueError, "senhas não conferem"):
                    module.configure()
            self.assertEqual(private.read_text(), initial)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaisesRegex(ValueError, "Prepare o OperaFrota"):
                module.save_config(fixture_config(), root=root)
            self.assertEqual(list(root.iterdir()), [])

    def test_invalid_gmail_key_does_not_replace_private_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _, private, _, initial = self.private_root(root)
            with patch.object(module, "ROOT", root), patch.object(
                module.sys.stdin, "isatty", return_value=True
            ), patch(
                "builtins.input", side_effect=["1", "fixture@gmail.com", ""]
            ), patch.object(
                module, "getpass", return_value="too-short"
            ), patch(
                "sys.stdout", StringIO()
            ):
                with self.assertRaisesRegex(ValueError, "16 caracteres"):
                    module.configure()
            self.assertEqual(private.read_text(), initial)

    def test_production_settings_prioritize_private_mail_and_use_tls(self):
        config = fixture_config()
        for port in [587, 465]:
            config["port"] = port
            env = os.environ.copy()
            env.update(
                PYTHONPATH=str(ROOT / "integrations/operafrota/project")
                + os.pathsep
                + str(ROOT / "integrations/operafrota"),
                SECRET_KEY="synthetic-" + "x" * 60,
                OPERAFROTA_SECRET_KEY="synthetic-" + "x" * 60,
                DOMAIN="portal.example.test",
                SMTP_HOST="old-portal-fixture.invalid",
                SMTP_PORT="invalid-old-portal-port",
                SMTP_USER="old-fixture",
                SMTP_PASSWORD="old-synthetic",
                SMTP_FROM="old@example.test",
            )
            env[ENV_KEY] = encode_config(config)
            code = """import os
import edson_config.settings as s
from corporate_access.mail_config import decode_config, ENV_KEY
c = decode_config(os.environ[ENV_KEY])
assert s.EMAIL_HOST == c['host']
assert s.EMAIL_HOST_USER == c['user']
assert s.EMAIL_HOST_PASSWORD == c['password']
assert s.DEFAULT_FROM_EMAIL == c['sender']
assert s.EMAIL_PORT == c['port']
assert s.EMAIL_USE_SSL == (c['port'] == 465)
assert s.EMAIL_USE_TLS == (c['port'] != 465)
"""
            result = subprocess.run(
                [sys.executable, "-c", code], env=env, capture_output=True, text=True
            )
            self.assertEqual(
                result.returncode,
                0,
                "Production SMTP settings check failed; credentials are not printed.",
            )


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
    EMAIL_HOST="smtp.gmail.com",
    EMAIL_PORT=587,
    EMAIL_HOST_USER="fixture@gmail.com",
    EMAIL_HOST_PASSWORD="synthetic-mail-password",
    DEFAULT_FROM_EMAIL="fixture@gmail.com",
    EMAIL_USE_TLS=True,
    EMAIL_USE_SSL=False,
)
class MailCheckTests(SimpleTestCase):
    def test_connection_check_does_not_send_email_or_touch_identities(self):
        connection = MagicMock()
        connection.open.return_value = True
        output = StringIO()
        with patch(
            "corporate_access.management.commands.operafrota_mailcheck.get_connection",
            return_value=connection,
        ):
            call_command("operafrota_mailcheck", stdout=output)
        connection.open.assert_called_once_with()
        connection.close.assert_called_once_with()
        connection.send_messages.assert_not_called()
        self.assertIn("Nenhum e-mail de teste", output.getvalue())
        self.assertNotIn("synthetic-mail-password", output.getvalue())

    def test_authentication_and_network_errors_do_not_expose_provider_payloads(self):
        failures = [
            (
                smtplib.SMTPAuthenticationError(
                    535, b"synthetic-secret-provider-detail"
                ),
                "SMTP recusou",
            ),
            (ssl.SSLError("synthetic-secret-provider-detail"), "validar TLS"),
            (TimeoutError("synthetic-secret-provider-detail"), "conectar ao SMTP"),
            (
                smtplib.SMTPServerDisconnected("synthetic-secret-provider-detail"),
                "SMTPServerDisconnected",
            ),
        ]
        for error, message in failures:
            with self.subTest(kind=type(error).__name__):
                connection = MagicMock()
                connection.open.side_effect = error
                with patch(
                    "corporate_access.management.commands.operafrota_mailcheck.get_connection",
                    return_value=connection,
                ):
                    with self.assertRaisesRegex(CommandError, message) as caught:
                        call_command("operafrota_mailcheck")
                self.assertNotIn(
                    "synthetic-secret-provider-detail", str(caught.exception)
                )
                connection.send_messages.assert_not_called()
                connection.close.assert_called_once_with()

    @override_settings(EMAIL_HOST="")
    def test_missing_configuration_stops_before_connecting(self):
        with patch(
            "corporate_access.management.commands.operafrota_mailcheck.get_connection"
        ) as connect:
            with self.assertRaisesRegex(CommandError, "Envio ainda não configurado"):
                call_command("operafrota_mailcheck")
        connect.assert_not_called()

    @override_settings(EMAIL_USE_TLS=False, EMAIL_USE_SSL=False)
    def test_unencrypted_smtp_is_not_accepted_by_diagnostics(self):
        with patch(
            "corporate_access.management.commands.operafrota_mailcheck.get_connection"
        ) as connect:
            with self.assertRaisesRegex(CommandError, "com TLS"):
                call_command("operafrota_mailcheck")
        connect.assert_not_called()

"""Exercise the access client against local, synthetic HTTP forms only."""

import contextlib
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs

spec = importlib.util.spec_from_file_location(
    "site_access", Path(__file__).resolve().parents[1] / "scripts/site-access.py"
)
access = importlib.util.module_from_spec(spec)
spec.loader.exec_module(access)
Client = access.SiteClient
PASSWORD = "Synthetic-Only-Access-123!"


class SiteFixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, text="", location=None, cookie=None):
        self.send_response(code)
        if location:
            self.send_header("Location", location)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(text.encode())

    def do_GET(self):
        self.server.requests.append(("GET", self.path))
        if self.path == "/escape":
            return self.reply(302, location="https://unrelated.example.invalid/private")
        cookies = SimpleCookie(self.headers.get("Cookie", ""))
        if self.path == "/login":
            return self.reply(200, "Portal login")
        if self.path == "/operafrota/acesso/entrar/":
            html = '<input name="csrfmiddlewaretoken" value="fixture-csrf">'
            if self.server.mode == "no_csrf":
                html = "Missing form token"
            return self.reply(
                200,
                html,
                cookie="operafrota_csrf=fixture-csrf; Path=/operafrota/; SameSite=Lax",
            )
        if self.path == "/admin/configuracoes":
            if self.server.mode == "public_without_cookie":
                return self.reply(200, "Misconfigured public page")
            if "edson_session" not in cookies:
                return self.reply(302, location="/login")
            if self.server.mode == "editor":
                return self.reply(302, location="/admin")
            return self.reply(200, "Private portal administration")
        if self.path == "/admin":
            return self.reply(200, "Editor menu")
        if self.path == "/operafrota/administracao/":
            if "operafrota_session" not in cookies:
                return self.reply(302, location="/operafrota/acesso/entrar/")
            return self.reply(
                200, '<input name="csrfmiddlewaretoken" value="fixture-csrf">'
            )
        self.reply(404)

    def do_POST(self):
        self.server.requests.append(("POST", self.path))
        fields = parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
        if self.headers.get("Origin") != self.server.origin or not self.headers.get(
            "Referer", ""
        ).startswith(self.server.origin + "/"):
            return self.reply(403)
        if self.server.mode == "throttled":
            return self.reply(429, "Sensitive response body must not be printed")
        if self.path in ["/api/actions/login", "/operafrota/acesso/entrar/"]:
            if fields.get("password") != [PASSWORD]:
                return self.reply(401, "Rejected " + fields.get("password", [""])[0])
        if self.path.startswith("/operafrota/"):
            cookies = SimpleCookie(self.headers.get("Cookie", ""))
            if (
                fields.get("csrfmiddlewaretoken") != ["fixture-csrf"]
                or "operafrota_csrf" not in cookies
            ):
                return self.reply(403)
        if self.path == "/api/actions/login":
            cookie = (
                None
                if self.server.mode == "public_without_cookie"
                else "edson_session=portal-session-secret; Path=/; HttpOnly; SameSite=Lax"
            )
            return self.reply(200, json.dumps({"redirect": "/admin"}), cookie=cookie)
        if self.path == "/operafrota/acesso/entrar/":
            if self.server.mode == "unverified":
                return self.reply(200, "Confirme seu e-mail")
            return self.reply(
                302,
                location="/operafrota/administracao/",
                cookie="operafrota_session=opera-session-secret; Path=/operafrota/; HttpOnly; SameSite=Lax",
            )
        if self.path == "/api/actions/logout":
            return self.reply(200, "{}", cookie="edson_session=; Max-Age=0; Path=/")
        if self.path == "/operafrota/acesso/sair/":
            return self.reply(
                302,
                location="/operafrota/acesso/entrar/",
                cookie="operafrota_session=; Max-Age=0; Path=/operafrota/",
            )
        self.reply(404)


class SiteAccessTests(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), SiteFixture)
        self.server.mode = "normal"
        self.server.requests = []
        self.origin = f"http://127.0.0.1:{self.server.server_port}"
        self.server.origin = self.origin
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary.name) / ".cache/site-access"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temporary.cleanup()

    def cli(self, action, environment=None, system="both"):
        values = {
            config[key]: ""
            for config in access.SYSTEMS.values()
            for key in ["email", "password"]
        }
        values.update(environment or {})
        output = io.StringIO()
        with patch.dict(os.environ, values), patch.object(
            access, "STATE_DIRECTORY", self.directory
        ), patch.object(
            access, "SiteClient", side_effect=lambda: Client(self.origin)
        ), contextlib.redirect_stdout(
            output
        ):
            result = access.main([action, "--system", system])
        return result, output.getvalue()

    def credentials(self):
        return {
            "EDSON_PORTAL_EMAIL": "portal.fixture@example.invalid",
            "EDSON_PORTAL_PASSWORD": PASSWORD,
            "OPERAFROTA_EMAIL": "opera.fixture@localiza.com",
            "OPERAFROTA_PASSWORD": PASSWORD,
        }

    def test_both_normal_logins_save_private_browser_states_without_printing_credentials(
        self,
    ):
        code, output = self.cli("login", self.credentials())
        self.assertEqual(code, 0)
        for value in [
            PASSWORD,
            "portal-session-secret",
            "opera-session-secret",
            "portal.fixture@example.invalid",
        ]:
            self.assertNotIn(value, output)
        self.assertEqual(stat.S_IMODE(self.directory.stat().st_mode), 0o700)
        for name, session_name in [
            ("portal", "edson_session"),
            ("operafrota", "operafrota_session"),
        ]:
            path = self.directory / f"{name}.json"
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            state = json.loads(path.read_text())
            session = next(
                cookie for cookie in state["cookies"] if cookie["name"] == session_name
            )
            self.assertTrue(session["httpOnly"])
            self.assertEqual(session["sameSite"], "Lax")
            self.assertEqual(state["origins"], [])

    def test_missing_secrets_do_not_make_network_requests_or_write_sessions(self):
        code, output = self.cli("login")
        self.assertEqual(code, 1)
        self.assertIn("OPERAFROTA_PASSWORD", output)
        self.assertEqual(self.server.requests, [])
        self.assertFalse(self.directory.exists())

    def test_wrong_password_is_not_echoed_and_is_tried_only_once(self):
        values = self.credentials()
        values["EDSON_PORTAL_PASSWORD"] = "Wrong-fixture-secret"
        code, output = self.cli("login", values, "portal")
        self.assertEqual(code, 1)
        self.assertNotIn(values["EDSON_PORTAL_PASSWORD"], output)
        self.assertEqual(
            [request for request in self.server.requests if request[0] == "POST"],
            [("POST", "/api/actions/login")],
        )
        self.assertFalse(self.directory.exists())

    def test_editor_or_unverified_corporate_account_is_not_treated_as_admin(self):
        for mode, system in [("editor", "portal"), ("unverified", "operafrota")]:
            self.server.mode = mode
            code, output = self.cli("login", self.credentials(), system)
            self.assertEqual(code, 1)
            self.assertIn("não foi liberada", output)
            self.assertFalse((self.directory / f"{system}.json").exists())

    def test_missing_csrf_token_stops_before_sending_a_password(self):
        self.server.mode = "no_csrf"
        code, output = self.cli("login", self.credentials(), "operafrota")
        self.assertEqual(code, 1)
        self.assertIn("CSRF", output)
        self.assertFalse(any(method == "POST" for method, _ in self.server.requests))

    def test_throttling_is_respected_without_retry_or_response_body_output(self):
        self.server.mode = "throttled"
        code, output = self.cli("login", self.credentials(), "portal")
        self.assertEqual(code, 1)
        self.assertIn("429", output)
        self.assertNotIn("Sensitive response body", output)
        self.assertEqual(sum(method == "POST" for method, _ in self.server.requests), 1)

    def test_redirects_and_imported_cookie_domains_cannot_leave_the_origin(self):
        client = Client(self.origin)
        with self.assertRaises(access.AccessError):
            client.request("/escape")
        with self.assertRaises(access.AccessError):
            client.request("https://unrelated.example.invalid/private")
        with self.assertRaises(access.AccessError):
            client.load_state({"cookies": [{"domain": "other.example.invalid"}]})
        self.assertEqual(self.server.requests, [("GET", "/escape")])

    def test_logout_uses_existing_sessions_and_removes_state_only_after_confirmation(
        self,
    ):
        self.assertEqual(self.cli("login", self.credentials())[0], 0)
        code, output = self.cli("logout")
        self.assertEqual(code, 0)
        self.assertNotIn("session-secret", output)
        self.assertFalse((self.directory / "portal.json").exists())
        self.assertFalse((self.directory / "operafrota.json").exists())

    def test_public_check_does_not_require_secrets_or_claim_admin_access(self):
        code, output = self.cli("check")
        self.assertEqual(code, 0)
        self.assertNotIn("administrador confirmado", output)
        self.assertFalse(self.directory.exists())
        self.assertTrue(all(method == "GET" for method, _ in self.server.requests))

    def test_public_admin_page_without_session_cookie_does_not_fake_authentication(
        self,
    ):
        self.server.mode = "public_without_cookie"
        code, output = self.cli("login", self.credentials(), "portal")
        self.assertEqual(code, 1)
        self.assertIn("cookie de sessão", output)
        self.assertFalse(self.directory.exists())

    def test_malformed_session_file_is_not_echoed_or_sent_to_the_site(self):
        self.directory.mkdir(parents=True)
        (self.directory / "portal.json").write_text(
            json.dumps(
                {"cookies": [{"domain": None, "value": "private-fixture-cookie"}]}
            )
        )
        code, output = self.cli("logout", system="portal")
        self.assertEqual(code, 1)
        self.assertNotIn("private-fixture-cookie", output)
        self.assertEqual(self.server.requests, [])


if __name__ == "__main__":
    unittest.main()

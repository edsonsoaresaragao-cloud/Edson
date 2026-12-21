#!/usr/bin/env python3
"""Use the site's normal logins and keep private Playwright session files."""

import argparse
from html.parser import HTMLParser
from http.client import HTTPException
from http.cookiejar import Cookie, CookieJar
import json
import os
from pathlib import Path
import tempfile
import urllib.error
import urllib.parse
import urllib.request

ORIGIN = "https://edson-oficina.tech"
STATE_DIRECTORY = Path(__file__).resolve().parents[1] / ".cache" / "site-access"
SYSTEMS = {
    "portal": {
        "email": "EDSON_PORTAL_EMAIL",
        "password": "EDSON_PORTAL_PASSWORD",
        "login": "/login",
        "submit": "/api/actions/login",
        "admin": "/admin/configuracoes",
        "logout": "/api/actions/logout",
    },
    "operafrota": {
        "email": "OPERAFROTA_EMAIL",
        "password": "OPERAFROTA_PASSWORD",
        "login": "/operafrota/acesso/entrar/",
        "submit": "/operafrota/acesso/entrar/",
        "admin": "/operafrota/administracao/",
        "logout": "/operafrota/acesso/sair/",
    },
}


class AccessError(Exception):
    pass


def same_origin(first, second):
    def identity(url):
        parsed = urllib.parse.urlsplit(url)
        return (
            parsed.scheme,
            parsed.hostname,
            parsed.port or (443 if parsed.scheme == "https" else 80),
        )

    return identity(first) == identity(second)


class SiteRedirects(urllib.request.HTTPRedirectHandler):
    def __init__(self, origin):
        self.origin = origin

    def redirect_request(self, request, fp, code, message, headers, new_url):
        if not same_origin(self.origin, new_url):
            raise AccessError(
                "O site redirecionou para outro domínio. Acesso interrompido."
            )
        return super().redirect_request(request, fp, code, message, headers, new_url)


class CSRFParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.token = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "input" and attrs.get("name") == "csrfmiddlewaretoken":
            self.token = attrs.get("value")


class SiteClient:
    def __init__(self, origin=ORIGIN):
        self.origin = origin.rstrip("/")
        self.cookies = CookieJar()
        # urllib uses the environment's proxy and default certificate trust.
        self.opener = urllib.request.build_opener(
            SiteRedirects(self.origin), urllib.request.HTTPCookieProcessor(self.cookies)
        )

    def request(self, path, fields=None, referer=None):
        url = urllib.parse.urljoin(self.origin + "/", path)
        if not same_origin(self.origin, url):
            raise AccessError("Destino fora do site configurado.")
        headers = {"User-Agent": "EdsonSiteAccess/1.0"}
        data = None
        if fields is not None:
            headers.update(
                {
                    "Origin": self.origin,
                    "Referer": self.origin + (referer or path),
                    "Content-Type": "application/x-www-form-urlencoded",
                }
            )
            data = urllib.parse.urlencode(fields).encode()
        try:
            with self.opener.open(
                urllib.request.Request(url, data=data, headers=headers), timeout=20
            ) as response:
                return (
                    response.status,
                    urllib.parse.urlsplit(response.url).path,
                    response.read().decode("utf-8", errors="replace"),
                )
        except urllib.error.HTTPError as error:
            if error.code == 429:
                raise AccessError(
                    "HTTP 429: limite de tentativas. Aguarde antes de tentar novamente."
                ) from None
            raise AccessError(
                f"O site recusou a solicitação (HTTP {error.code})."
            ) from None
        except (urllib.error.URLError, TimeoutError, OSError, HTTPException):
            raise AccessError(
                "Conexão indisponível. Confira a liberação do domínio, o proxy e os certificados do ambiente."
            ) from None

    def csrf(self, path):
        _, _, html = self.request(path)
        parser = CSRFParser()
        parser.feed(html)
        if not parser.token:
            raise AccessError(
                "O formulário de acesso não forneceu o token CSRF esperado."
            )
        return parser.token

    def login(self, system, email, password):
        config = SYSTEMS[system]
        fields = {"email": email, "password": password}
        if system == "operafrota":
            fields["csrfmiddlewaretoken"] = self.csrf(config["login"])
        else:
            self.request(config["login"])
        self.request(config["submit"], fields, config["login"])
        _, destination, _ = self.request(config["admin"])
        if destination.rstrip("/") != config["admin"].rstrip("/"):
            raise AccessError(
                f"{system}: a sessão administrativa não foi liberada. Confira o perfil, a conta ativa e, no OperaFrota, a confirmação do e-mail."
            )
        state = self.storage_state()
        session_name = "edson_session" if system == "portal" else "operafrota_session"
        if not any(
            cookie["name"] == session_name and cookie["value"]
            for cookie in state["cookies"]
        ):
            raise AccessError(
                f"{system}: o site não forneceu o cookie de sessão esperado."
            )
        return state

    def storage_state(self):
        return {
            "cookies": [
                {
                    "name": cookie.name,
                    "value": cookie.value,
                    "domain": cookie.domain,
                    "path": cookie.path,
                    "expires": cookie.expires if cookie.expires is not None else -1,
                    "httpOnly": cookie.has_nonstandard_attr("HttpOnly"),
                    "secure": cookie.secure,
                    "sameSite": str(
                        cookie.get_nonstandard_attr("SameSite", "Lax")
                    ).capitalize(),
                }
                for cookie in self.cookies
                if cookie.domain.lstrip(".")
                == urllib.parse.urlsplit(self.origin).hostname
            ],
            "origins": [],
        }

    def load_state(self, state):
        for item in state["cookies"]:
            # Restrict imported state to the intended host, including Domain cookies.
            if (
                item["domain"].lstrip(".")
                != urllib.parse.urlsplit(self.origin).hostname
            ):
                raise AccessError("A sessão salva contém um domínio diferente do site.")
            rest = {"SameSite": item.get("sameSite", "Lax")}
            if item.get("httpOnly"):
                rest["HttpOnly"] = None
            self.cookies.set_cookie(
                Cookie(
                    version=0,
                    name=item["name"],
                    value=item["value"],
                    port=None,
                    port_specified=False,
                    domain=item["domain"],
                    domain_specified=item["domain"].startswith("."),
                    domain_initial_dot=item["domain"].startswith("."),
                    path=item["path"],
                    path_specified=True,
                    secure=item.get("secure", True),
                    expires=item["expires"] if item["expires"] >= 0 else None,
                    discard=False,
                    comment=None,
                    comment_url=None,
                    rest=rest,
                )
            )

    def logout(self, system):
        config = SYSTEMS[system]
        fields = {}
        if system == "operafrota":
            fields["csrfmiddlewaretoken"] = self.csrf(config["admin"])
        self.request(config["logout"], fields, config["admin"])
        _, destination, _ = self.request(config["admin"])
        if destination.rstrip("/") != config["login"].rstrip("/"):
            raise AccessError(
                f"{system}: o site não confirmou o encerramento da sessão."
            )


def save_state(directory, system, state):
    if directory.is_symlink():
        raise AccessError("Use uma pasta privada regular para as sessões.")
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    directory.chmod(0o700)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", dir=directory, delete=False, encoding="utf-8"
        ) as output:
            temporary = Path(output.name)
            json.dump(state, output)
        temporary.chmod(0o600)
        temporary.replace(directory / f"{system}.json")
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Acesso normal aos painéis do portal e do OperaFrota."
    )
    parser.add_argument("action", choices=["check", "login", "logout"])
    parser.add_argument(
        "--system", choices=["portal", "operafrota", "both"], default="both"
    )
    options = parser.parse_args(argv)
    systems = list(SYSTEMS) if options.system == "both" else [options.system]
    try:
        if options.action == "login":
            missing = []
            for name in systems:
                for key in ["email", "password"]:
                    variable = SYSTEMS[name][key]
                    if not os.environ.get(variable):
                        missing.append(variable)
            if missing:
                raise AccessError(
                    "Configure os campos secretos do ambiente: " + ", ".join(missing)
                )
        for name in systems:
            client = SiteClient()
            config = SYSTEMS[name]
            state_file = STATE_DIRECTORY / f"{name}.json"
            if options.action == "check":
                status, destination, _ = client.request(config["login"])
                print(
                    json.dumps(
                        {"sistema": name, "http": status, "pagina": destination},
                        ensure_ascii=False,
                    )
                )
            elif options.action == "login":
                state = client.login(
                    name, os.environ[config["email"]], os.environ[config["password"]]
                )
                save_state(STATE_DIRECTORY, name, state)
                print(
                    json.dumps(
                        {
                            "sistema": name,
                            "acesso": "administrador confirmado",
                            "sessao": str(
                                state_file.relative_to(STATE_DIRECTORY.parent.parent)
                            ),
                        },
                        ensure_ascii=False,
                    )
                )
            else:
                if not state_file.is_file() or state_file.is_symlink():
                    raise AccessError(f"{name}: sessão privada salva não encontrada.")
                client.load_state(json.loads(state_file.read_text()))
                client.logout(name)
                state_file.unlink()
                print(
                    json.dumps(
                        {"sistema": name, "acesso": "sessão encerrada"},
                        ensure_ascii=False,
                    )
                )
        return 0
    except (
        AccessError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
    ) as error:
        # Never include response bodies, exception URLs, cookies or passwords.
        message = (
            str(error)
            if isinstance(error, AccessError)
            else "Não foi possível usar a sessão privada salva."
        )
        print(json.dumps({"ok": False, "erro": message}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

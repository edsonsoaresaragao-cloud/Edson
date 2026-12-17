"""Configure only OperaFrota's private SMTP credentials from an interactive VPS terminal."""

from datetime import datetime, timezone
from getpass import getpass
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "integrations" / "operafrota"))
from corporate_access.mail_config import ENV_KEY, encode_config


def save_config(config, root=None):
    root = root if root is not None else ROOT
    encoded = encode_config(config)
    state = root / ".cache" / "hostinger"
    destination = state / "operafrota.env"
    if not destination.is_file() or destination.is_symlink():
        raise ValueError("Prepare o OperaFrota antes de configurar o e-mail.")
    content = destination.read_text()
    replacement = ENV_KEY + "=" + encoded
    result = []
    replaced = False
    for line in content.splitlines():
        if re.match(r"^\s*" + ENV_KEY + r"\s*=", line):
            if not replaced:
                result.append(replacement)
                replaced = True
        else:
            result.append(line)
    if not replaced:
        result.append(replacement)
    backups = state / "mail-config-backups"
    backups.mkdir(exist_ok=True, mode=0o700)
    backups.chmod(0o700)
    backup = backups / (
        "before-mail-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f") + ".env"
    )
    shutil.copyfile(destination, backup)
    backup.chmod(0o600)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=state,
            prefix=".operafrota-mail-",
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            os.chmod(temporary, 0o600)
            handle.write("\n".join(result) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, destination)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def configure():
    if not sys.stdin.isatty():
        raise ValueError("Execute no Console web interativo da Hostinger.")
    private_env = ROOT / ".cache" / "hostinger" / "operafrota.env"
    if not private_env.is_file() or private_env.is_symlink():
        raise ValueError("Prepare primeiro o OperaFrota.")
    print("Envio de e-mails do OperaFrota. A senha ficará oculta.")
    print("1 — Gmail pessoal (senha de app Google)")
    print("2 — E-mail Hostinger (senha da caixa de e-mail)")
    print("3 — Outro servidor SMTP")
    provider = input("Serviço [1]: ").strip() or "1"
    if provider == "1":
        host, port = "smtp.gmail.com", 587
        print("Use uma senha de app, gerada após ativar a verificação em duas etapas:")
        print("https://myaccount.google.com/apppasswords")
        print("A senha normal do Gmail não deve ser usada neste campo.")
    elif provider == "2":
        host, port = "smtp.hostinger.com", 465
        print("Use uma caixa Hostinger já criada e a senha dessa caixa de e-mail.")
    elif provider == "3":
        host = input("Hostname SMTP (sem https://): ").strip()
        try:
            port = int(input("Porta SMTP [587]: ").strip() or "587")
        except ValueError:
            raise ValueError("Porta SMTP inválida.") from None
    else:
        raise ValueError("Escolha 1, 2 ou 3.")
    user_prompt = (
        "Seu Gmail pessoal completo (REMETENTE): "
        if provider == "1"
        else "E-mail/usuário da conta REMETENTE: "
    )
    user = input(user_prompt).strip()
    sender = input("Endereço remetente [igual ao usuário]: ").strip() or user
    password = getpass("Senha de app/SMTP da conta remetente (oculta): ")
    if provider == "1":
        password = "".join(password.split())
        if not re.fullmatch(r"[A-Za-z0-9]{16}", password):
            raise ValueError(
                "A senha de app Google precisa ter 16 caracteres, sem contar os espaços. Configuração mantida."
            )
    else:
        repeat = getpass("Repita a senha de app/SMTP: ")
        if password != repeat:
            raise ValueError("As senhas não conferem. Configuração mantida.")
    save_config(
        {
            "host": host,
            "port": port,
            "user": user,
            "password": password,
            "sender": sender,
        }
    )
    print("Configuração privada de e-mail salva. Senha não exibida.")
    print("O banco e as permissões foram preservados. Aplicando ao OperaFrota...")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        configure()
    except (OSError, UnicodeError):
        print(
            "Não foi possível salvar. Confira os dados, a instalação e as permissões do arquivo privado. Nenhuma senha foi exibida.",
            file=sys.stderr,
        )
        sys.exit(1)
    except ValueError as exc:
        # Only validation errors with constant, non-secret messages reach here.
        print(str(exc), file=sys.stderr)
        sys.exit(1)
    except (KeyboardInterrupt, EOFError):
        print("\nConfiguração cancelada.", file=sys.stderr)
        sys.exit(1)

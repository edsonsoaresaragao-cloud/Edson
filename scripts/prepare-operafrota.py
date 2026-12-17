"""Create a private copy of complete source and an optional SQLite snapshot.

Never execute uploaded correction scripts or publish source credentials/databases.
"""

import argparse
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import stat
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent.parent
REQUIRED = [
    "manage.py",
    "requirements.txt",
    "config/settings.py",
    "config/urls.py",
    "config/wsgi.py",
    "accounts",
    "vehicles",
    "tracking",
    "dashboards",
    "imports_app",
    "audits",
    "suppliers",
    "templates",
    "static",
    "operations",
]


def missing_source(source):
    return [name for name in REQUIRED if not (source / name).exists()]


def excluded(directory, names):
    excluded_names = []
    for name in names:
        p = Path(directory) / name
        if (
            p.is_symlink()
            or name.startswith(".env")
            or name
            in {
                ".git",
                ".venv",
                "venv",
                "__pycache__",
                "media",
                "staticfiles",
                ".cache",
                "node_modules",
            }
            or name.startswith("backup")
            or name.endswith(
                (".sqlite3", ".sqlite3-wal", ".sqlite3-shm", ".pyc", ".dump", ".sql")
            )
        ):
            excluded_names.append(name)
    return excluded_names


def prepare(source, database=None, allow_empty=False, media=None):
    source = source.resolve(strict=True)
    missing = missing_source(source)
    if missing:
        raise ValueError("Projeto incompleto. Faltam: " + ", ".join(missing))
    if database is None and not allow_empty:
        raise ValueError(
            "Informe --database com o SQLite existente, ou --new-database para uma base vazia explícita."
        )
    if media is not None and not media.is_dir():
        raise ValueError("A pasta de anexos informada não existe.")
    media = media if media is not None else source / "media"
    if media.is_symlink() or (media.exists() and not media.is_dir()):
        raise ValueError("Use uma pasta de anexos regular, sem link simbólico.")
    state = ROOT / ".cache" / "hostinger"
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    config = state / "operafrota.env"
    destination = state / "operafrota-source"
    data = state / "operafrota-data"
    if config.exists() or destination.exists() or data.exists():
        raise ValueError("A preparação já existe. Nenhum arquivo foi substituído.")
    if database:
        database = database.resolve(strict=True)
        with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as connection:
            if connection.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError(
                    "A cópia SQLite precisa ser verificada antes da instalação."
                )
    shutil.copytree(source, destination, ignore=excluded)
    data.mkdir(mode=0o700)
    if media.is_dir():
        shutil.copytree(media, data / "media", ignore=excluded)
    if database:
        with sqlite3.connect(
            database.as_uri() + "?mode=ro", uri=True
        ) as original, sqlite3.connect(data / "db.sqlite3") as snapshot:
            original.backup(snapshot)
    uid, gid = (1000, 1000) if os.geteuid() == 0 else (os.getuid(), os.getgid())
    for parent in [destination, data]:
        for p in [parent, *parent.rglob("*")]:
            mode = 0o700 if p.is_dir() else 0o600
            if p.is_file() and p.stat().st_mode & stat.S_IXUSR:
                mode = 0o700
            p.chmod(mode)
            if os.geteuid() == 0:
                os.chown(p, uid, gid)

    # Compose parses this file; it is never sourced as a shell script.
    def quote(value):
        if any(c in str(value) for c in "'\r\n"):
            raise ValueError("Use um caminho sem apóstrofos ou quebras de linha.")
        return "'" + str(value) + "'"

    content = "\n".join(
        [
            "OPERAFROTA_SOURCE_DIR=" + quote(destination),
            "OPERAFROTA_DATA_DIR=" + quote(data),
            "OPERAFROTA_UID=" + str(uid),
            "OPERAFROTA_GID=" + str(gid),
            "OPERAFROTA_BUNDLED_SOURCE="
            + (
                "1"
                if source == (ROOT / "integrations/operafrota/project").resolve()
                else "0"
            ),
            "OPERAFROTA_SECRET_KEY=" + secrets.token_hex(48),
            "",
        ]
    )
    with config.open("x") as handle:
        handle.write(content)
    config.chmod(0o600)
    print(
        "Fonte copiada e configuração privada criada. O banco original foi preservado."
    )
    print(
        "Confira SMTP no .env do portal. Depois execute: bash scripts/operafrota.sh start"
    )


def refresh_bundled():
    state = ROOT / ".cache" / "hostinger"
    config = state / "operafrota.env"
    if not config.is_file():
        raise ValueError("Prepare primeiro o OperaFrota.")
    values = dict(
        line.split("=", 1)
        for line in config.read_text().splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    )
    if values.get("OPERAFROTA_BUNDLED_SOURCE") != "1":
        return
    source = ROOT / "integrations" / "operafrota" / "project"
    missing = missing_source(source)
    if missing:
        raise ValueError("Fonte integrada incompleta. Faltam: " + ", ".join(missing))
    destination = state / "operafrota-source"
    if (
        values.get("OPERAFROTA_SOURCE_DIR") != "'" + str(destination) + "'"
        or not destination.is_dir()
    ):
        raise ValueError("O caminho da fonte não corresponde à configuração gerada.")
    staging = state / ("operafrota-source-new-" + secrets.token_hex(6))
    shutil.copytree(source, staging, ignore=excluded)
    uid, gid = int(values["OPERAFROTA_UID"]), int(values["OPERAFROTA_GID"])
    for path in [staging, *staging.rglob("*")]:
        path.chmod(0o700 if path.is_dir() else 0o600)
        if os.geteuid() == 0:
            os.chown(path, uid, gid)
    backups = state / "operafrota-source-backups"
    backups.mkdir(exist_ok=True, mode=0o700)
    backup = backups / (
        datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        + "-"
        + secrets.token_hex(4)
    )
    destination.rename(backup)
    try:
        staging.rename(destination)
    except OSError:
        backup.rename(destination)
        raise
    print(
        "Código integrado atualizado; banco, anexos e configuração privada preservados."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source", type=Path, nargs="?", default=ROOT / "integrations/operafrota/project"
    )
    parser.add_argument("database", type=Path, nargs="?")
    parser.add_argument("--database", dest="database_path", type=Path)
    parser.add_argument(
        "--media", type=Path, help="Pasta privada com os anexos originais"
    )
    parser.add_argument("--refresh-bundled", action="store_true")
    parser.add_argument("--new-database", action="store_true")
    args = parser.parse_args()
    try:
        if args.refresh_bundled:
            refresh_bundled()
        else:
            prepare(
                args.source,
                args.database_path or args.database,
                allow_empty=args.new_database,
                media=args.media,
            )
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)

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

ROOT = Path(__file__).resolve().parent.parent
REQUIRED = ["manage.py", "requirements.txt", "config/settings.py", "config/urls.py", "config/wsgi.py", "accounts", "vehicles", "tracking", "dashboards", "imports_app", "audits", "suppliers", "templates", "static"]


def missing_source(source):
    return [name for name in REQUIRED if not (source / name).exists()]


def excluded(directory, names):
    excluded_names = []
    for name in names:
        p = Path(directory) / name
        if (p.is_symlink() or name.startswith(".env") or name in {".git", ".venv", "venv", "__pycache__", "media", "staticfiles", ".cache", "node_modules"} or name.startswith("backup") or name.endswith((".sqlite3", ".sqlite3-wal", ".sqlite3-shm", ".pyc", ".dump", ".sql"))):
            excluded_names.append(name)
    return excluded_names


def prepare(source, database=None):
    source = source.resolve(strict=True)
    missing = missing_source(source)
    if missing:
        raise ValueError("Projeto incompleto. Faltam: " + ", ".join(missing))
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
                raise ValueError("A cópia SQLite precisa ser verificada antes da instalação.")
    shutil.copytree(source, destination, ignore=excluded)
    data.mkdir(mode=0o700)
    if (source / "media").is_dir() and not (source / "media").is_symlink():
        shutil.copytree(source / "media", data / "media", ignore=excluded)
    if database:
        with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as original, sqlite3.connect(data / "db.sqlite3") as snapshot:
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
    content = "\n".join([
        "OPERAFROTA_SOURCE_DIR=" + quote(destination),
        "OPERAFROTA_DATA_DIR=" + quote(data),
        "OPERAFROTA_UID=" + str(uid),
        "OPERAFROTA_GID=" + str(gid),
        "OPERAFROTA_SECRET_KEY=" + secrets.token_hex(48),
        "",
    ])
    with config.open("x") as handle:
        handle.write(content)
    config.chmod(0o600)
    print("Fonte copiada e configuração privada criada. O banco original foi preservado.")
    print("Confira SMTP no .env do portal. Depois execute: bash scripts/operafrota.sh start")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("database", type=Path, nargs="?")
    args = parser.parse_args()
    try:
        prepare(args.source, args.database)
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)

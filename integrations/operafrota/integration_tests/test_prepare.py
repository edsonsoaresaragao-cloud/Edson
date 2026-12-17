import importlib.util
from pathlib import Path
import sqlite3
import tempfile
from unittest import TestCase
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "prepare-operafrota.py"
spec = importlib.util.spec_from_file_location("prepare_operafrota", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class PreparationTests(TestCase):
    def full_source(self, source):
        for name in module.REQUIRED:
            target = source / name
            if "." in target.name:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("# synthetic source")
            else:
                target.mkdir(parents=True, exist_ok=True)

    def test_complete_source_is_required_before_any_configuration_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "partial"
            source.mkdir()
            (source / "manage.py").write_text("# fixture")
            with patch.object(module, "ROOT", root / "portal"), self.assertRaisesRegex(
                ValueError, "Projeto incompleto"
            ):
                module.prepare(source)
            self.assertFalse((root / "portal").exists())

    def test_private_snapshot_preserves_original_and_excludes_source_credentials(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            for name in module.REQUIRED:
                target = source / name
                if "." in target.name:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text("# synthetic source")
                else:
                    target.mkdir(parents=True, exist_ok=True)
            (source / ".env").write_text("SECRET_KEY=source-key-must-not-be-copied")
            media = root / "original-media"
            media.mkdir()
            (media / "fixture.txt").write_text("synthetic attachment")
            database = source / "db.sqlite3"
            with sqlite3.connect(database) as connection:
                connection.execute("CREATE TABLE fixture(value TEXT)")
                connection.execute("INSERT INTO fixture VALUES ('synthetic')")
            before = database.read_bytes()
            portal = root / "portal"
            with patch.object(module, "ROOT", portal):
                module.prepare(source, database, media=media)
                state = portal / ".cache" / "hostinger"
                self.assertFalse((state / "operafrota-source" / ".env").exists())
                self.assertFalse((state / "operafrota-source" / "db.sqlite3").exists())
                self.assertTrue(
                    (state / "operafrota-data" / "media" / "fixture.txt").exists()
                )
                self.assertEqual(
                    (media / "fixture.txt").read_text(), "synthetic attachment"
                )
                config = state / "operafrota.env"
                self.assertEqual(config.stat().st_mode & 0o777, 0o600)
                self.assertNotIn("source-key-must-not-be-copied", config.read_text())
                with sqlite3.connect(
                    state / "operafrota-data" / "db.sqlite3"
                ) as connection:
                    self.assertEqual(
                        connection.execute("SELECT value FROM fixture").fetchone()[0],
                        "synthetic",
                    )
                self.assertEqual(database.read_bytes(), before)
                secret_before = config.read_bytes()
                with self.assertRaisesRegex(
                    ValueError, "Nenhum arquivo foi substituído"
                ):
                    module.prepare(source, database)
                self.assertEqual(config.read_bytes(), secret_before)

    def test_bundled_updates_replace_only_source_and_preserve_private_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            portal = Path(tmp) / "portal"
            source = portal / "integrations" / "operafrota" / "project"
            self.full_source(source)
            template = source / "templates" / "fixture.html"
            template.write_text("version one")
            with patch.object(module, "ROOT", portal):
                module.prepare(source, allow_empty=True)
                state = portal / ".cache" / "hostinger"
                config = state / "operafrota.env"
                config_before = config.read_bytes()
                (state / "operafrota-data" / "fixture.bin").write_bytes(
                    b"private content"
                )
                template.write_text("version two")
                (source / ".env").write_text("SECRET_KEY=must-not-be-copied")
                module.refresh_bundled()
                self.assertEqual(
                    (
                        state / "operafrota-source" / "templates" / "fixture.html"
                    ).read_text(),
                    "version two",
                )
                self.assertFalse((state / "operafrota-source" / ".env").exists())
                self.assertEqual(
                    (state / "operafrota-data" / "fixture.bin").read_bytes(),
                    b"private content",
                )
                self.assertEqual(config.read_bytes(), config_before)
                backups = list((state / "operafrota-source-backups").iterdir())
                self.assertEqual(len(backups), 1)
                self.assertEqual(
                    (backups[0] / "templates" / "fixture.html").read_text(),
                    "version one",
                )
                (source / "operations").rmdir()
                with self.assertRaisesRegex(ValueError, "Fonte integrada incompleta"):
                    module.refresh_bundled()
                self.assertEqual(
                    (
                        state / "operafrota-source" / "templates" / "fixture.html"
                    ).read_text(),
                    "version two",
                )

    def test_empty_database_requires_an_explicit_choice(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            self.full_source(source)
            with patch.object(
                module, "ROOT", Path(tmp) / "portal"
            ), self.assertRaisesRegex(ValueError, "--database"):
                module.prepare(source)
            self.assertFalse((Path(tmp) / "portal").exists())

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
    def test_complete_source_is_required_before_any_configuration_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "partial"
            source.mkdir()
            (source / "manage.py").write_text("# fixture")
            with patch.object(module, "ROOT", root / "portal"), self.assertRaisesRegex(ValueError, "Projeto incompleto"):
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
            (source / "media").mkdir()
            (source / "media" / "fixture.txt").write_text("synthetic attachment")
            database = source / "db.sqlite3"
            with sqlite3.connect(database) as connection:
                connection.execute("CREATE TABLE fixture(value TEXT)")
                connection.execute("INSERT INTO fixture VALUES ('synthetic')")
            before = database.read_bytes()
            portal = root / "portal"
            with patch.object(module, "ROOT", portal):
                module.prepare(source, database)
                state = portal / ".cache" / "hostinger"
                self.assertFalse((state / "operafrota-source" / ".env").exists())
                self.assertFalse((state / "operafrota-source" / "db.sqlite3").exists())
                self.assertTrue((state / "operafrota-data" / "media" / "fixture.txt").exists())
                config = state / "operafrota.env"
                self.assertEqual(config.stat().st_mode & 0o777, 0o600)
                self.assertNotIn("source-key-must-not-be-copied", config.read_text())
                with sqlite3.connect(state / "operafrota-data" / "db.sqlite3") as connection:
                    self.assertEqual(connection.execute("SELECT value FROM fixture").fetchone()[0], "synthetic")
                self.assertEqual(database.read_bytes(), before)
                secret_before = config.read_bytes()
                with self.assertRaisesRegex(ValueError, "Nenhum arquivo foi substituído"):
                    module.prepare(source, database)
                self.assertEqual(config.read_bytes(), secret_before)

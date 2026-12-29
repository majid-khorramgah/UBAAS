"""Portable stdlib unittest entry point, without the database pytest conftest."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from src.desktop_release.paths import app_home, safe_storage
from src.desktop_release.profile import ConnectionProfile, save_profile, load_profile, import_env
from src.desktop_release.database import migration_config
from src.desktop_release.version import DB_HEAD, VERSION
from alembic.script import ScriptDirectory

class ReleaseTests(unittest.TestCase):
    def test_platform_data(self):
        with tempfile.TemporaryDirectory() as d:
            h=Path(d).resolve()
            self.assertEqual(app_home({}, "linux",h),h/".local/share/UBAAS")
            self.assertEqual(app_home({}, "darwin",h),h/"Library/Application Support/UBAAS")
            self.assertEqual(app_home({}, "win32",h),h/"AppData/Local/UBAAS")
            self.assertEqual(app_home({"UBAAS_HOME":str(h/"custom")},"linux",h),h/"custom")
            with self.assertRaises(ValueError):app_home({"UBAAS_HOME":"relative"},"linux",h)
    def test_password_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            h=Path(d).resolve();p=ConnectionProfile.from_fields("localhost",5433,"ubaas_db","ubaas_user","p@ss:#?/%",h/"data")
            self.assertNotIn("p@ss",repr(p))
            f=h/"connection.json";save_profile(f,p);self.assertEqual(load_profile(f),p)
            if os.name!="nt":self.assertEqual(f.stat().st_mode & 0o777,0o600)
    def test_invalid_profiles(self):
        with tempfile.TemporaryDirectory() as d:
            for url in ("sqlite:///x","postgresql://u@remote/db","postgresql://u@localhost/db?options=-c","postgresql://localhost/db"):
                with self.subTest(url=url),self.assertRaises(ValueError):ConnectionProfile(url,Path(d))
            self.assertIn("verify-full",ConnectionProfile("postgresql://u@remote/db?sslmode=verify-full",Path(d)).url)
            with self.assertRaises(ValueError):safe_storage("relative")
    def test_env_import(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();f=root/".env";f.write_text("DATABASE_URL=postgresql://u@localhost/db\nSTORAGE_ROOT=media\n")
            self.assertEqual(import_env(f).storage,root/"media")
    def test_migrations(self):
        self.assertEqual(VERSION,"0.3.1")
        self.assertEqual(ScriptDirectory.from_config(migration_config()).get_heads(),[DB_HEAD])

if __name__=="__main__":unittest.main()

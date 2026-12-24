import tempfile
import unittest
from pathlib import Path
from src.config.database_isolation import IsolationError, target, validate_test_environment

LIVE = "postgresql+psycopg://researcher:secret@localhost:5433/ubaas_db"
TEST = "postgresql+psycopg://ubaas_test_user:secret@localhost:5434/ubaas_test_db"

class IsolationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.live = Path(self.temp.name) / "research"
        self.test = Path(self.temp.name) / "tests"

    def test_valid(self):
        url, root = validate_test_environment(LIVE, TEST, self.live, self.test)
        self.assertEqual((url, root), (TEST, self.test.resolve()))

    def test_reject_same_url(self):
        with self.assertRaises(IsolationError):
            validate_test_environment(LIVE, LIVE, self.live, self.test)

    def test_reject_same_name_even_different_host(self):
        with self.assertRaises(IsolationError):
            validate_test_environment(LIVE.replace("ubaas_db", "ubaas_test_db"), TEST, self.live, self.test)

    def test_reject_shared_role(self):
        with self.assertRaises(IsolationError):
            validate_test_environment(LIVE.replace("researcher", "ubaas_test_user"), TEST, self.live, self.test)

    def test_reject_missing(self):
        for url in ("", None):
            with self.assertRaises(IsolationError):
                validate_test_environment(LIVE, url, self.live, self.test)

    def test_reject_url_options(self):
        with self.assertRaises(IsolationError):
            target(TEST + "?dbname=ubaas_db")

    def test_reject_nested_paths(self):
        for child in (self.live, self.live / "child", self.live.parent):
            with self.subTest(child=child), self.assertRaises(IsolationError):
                validate_test_environment(LIVE, TEST, self.live, child)

    def test_resolve_symlink(self):
        self.live.mkdir()
        try:
            self.test.symlink_to(self.live, target_is_directory=True)
        except OSError:
            self.skipTest("symlink not available")
        with self.assertRaises(IsolationError):
            validate_test_environment(LIVE, TEST, self.live, self.test)

    def test_parse_does_not_expose_password(self):
        self.assertNotIn("secret", repr(target(TEST)))

if __name__ == "__main__":
    unittest.main()

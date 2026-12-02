import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))
import database


class ServerDatabaseSmokeTest(unittest.TestCase):
    def test_master_records_table_exists(self):
        original = database.DB_PATH
        try:
            with tempfile.TemporaryDirectory() as folder:
                database.DB_PATH = Path(folder) / "server.db"
                database.init_db()
                connection = database.get_connection()
                try:
                    row = connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name='master_records'"
                    ).fetchone()
                    self.assertIsNotNone(row)
                finally:
                    connection.close()
        finally:
            database.DB_PATH = original


if __name__ == "__main__":
    unittest.main()

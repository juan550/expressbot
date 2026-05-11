import concurrent.futures
import tempfile
import unittest
from pathlib import Path

from Telegram_Manager.core.database import Database


class DatabaseExecuteTests(unittest.TestCase):
    def test_execute_helpers_handle_parallel_rw(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            db = Database(str(db_path))

            def writer(idx: int):
                db.execute_write(
                    "INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)",
                    (idx, f"u{idx}"),
                )
                return db.execute_read_one(
                    "SELECT username FROM users WHERE user_id=?",
                    (idx,),
                )

            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                futures = [pool.submit(writer, i) for i in range(1, 101)]
                results = [f.result() for f in futures]

            self.assertEqual(len(results), 100)
            count = db.execute_read_one("SELECT COUNT(*) FROM users")
            self.assertIsNotNone(count)
            self.assertGreaterEqual(count[0], 100)


if __name__ == "__main__":
    unittest.main()

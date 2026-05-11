import tempfile
import unittest
from pathlib import Path

from Telegram_Manager.core.database import Database


class AccountLockTests(unittest.TestCase):
    def test_same_owner_can_reclaim_lock_but_other_owner_cannot(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "locks.db"
            db = Database(str(db_path))
            db.add_account(
                user_id=100,
                phone="+10000000001",
                session_file="session_100_1",
                api_id=1,
                api_hash="hash",
                username="@worker100",
            )

            account_id = db.get_account_id(100, "+10000000001")
            self.assertIsNotNone(account_id)

            self.assertTrue(db.acquire_account_lock(account_id, 100, "tok-a"))
            self.assertFalse(db.acquire_account_lock(account_id, 200, "tok-other"))

            self.assertTrue(db.acquire_account_lock(account_id, 100, "tok-b"))
            row = db.get_account_lock(account_id)
            self.assertIsNotNone(row)
            self.assertEqual(str(row[2]), "tok-b")

            self.assertEqual(db.release_account_lock(account_id, 100, "tok-a"), 0)
            self.assertEqual(db.release_account_lock(account_id, 100, "tok-b"), 1)


if __name__ == "__main__":
    unittest.main()

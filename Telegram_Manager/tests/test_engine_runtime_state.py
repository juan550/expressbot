import tempfile
import time
import unittest
from pathlib import Path

from Telegram_Manager.core.database import Database


class EngineRuntimeStateTests(unittest.TestCase):
    def test_engine_runtime_lifecycle_and_restore_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "runtime.db"
            db = Database(str(db_path))

            user_id = 101
            project_id = 501
            token = "tok-1"

            db.set_engine_desired_state(user_id, project_id, "group", 1)
            row = db.get_engine_state(user_id, project_id, "group")
            self.assertIsNotNone(row)
            self.assertEqual(int(row[3]), 1)
            self.assertEqual(str(row[4]), "stopped")

            db.mark_engine_starting(user_id, project_id, "group", token)
            row = db.get_engine_state(user_id, project_id, "group")
            self.assertEqual(str(row[4]), "starting")
            self.assertEqual(str(row[10]), token)

            db.mark_engine_running(user_id, project_id, "group", token)
            db.touch_engine_heartbeat(user_id, project_id, "group", token)
            row = db.get_engine_state(user_id, project_id, "group")
            self.assertEqual(str(row[4]), "running")
            self.assertGreater(int(row[5]), 0)

            fresh = db.list_engines_to_restore(engine_kind="group", stale_after_sec=120)
            self.assertEqual(len(fresh), 0)

            old_ts = int(time.time()) - 1000
            db.execute_write(
                "UPDATE engine_runtime_state SET last_heartbeat=?, runtime_status='running' WHERE user_id=? AND project_id=? AND engine_kind='group'",
                (old_ts, user_id, project_id),
            )
            stale = db.list_engines_to_restore(engine_kind="group", stale_after_sec=120)
            self.assertEqual(len(stale), 1)
            self.assertEqual(int(stale[0][0]), user_id)
            self.assertEqual(int(stale[0][1]), project_id)

            db.set_engine_desired_state(user_id, project_id, "group", 0)
            none_after_stop = db.list_engines_to_restore(engine_kind="group", stale_after_sec=120)
            self.assertEqual(len(none_after_stop), 0)

            db.mark_engine_stopped(user_id, project_id, "group", token, reason="manual_stop")
            row = db.get_engine_state(user_id, project_id, "group")
            self.assertEqual(str(row[4]), "stopped")
            self.assertEqual(str(row[8]), "manual_stop")


if __name__ == "__main__":
    unittest.main()


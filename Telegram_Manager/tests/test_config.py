import importlib.util
import os
import unittest
from pathlib import Path


CONFIG_PATH = Path(__file__).resolve().parents[1] / "core" / "config.py"
ENV_KEYS = {
    "API_ID",
    "API_HASH",
    "BOT_TOKEN",
    "ADMIN_IDS",
    "ADMIN_ID",
    "OWNER_IDS",
    "DB_NAME",
    "SESSIONS_DIR",
    "USER_DATA_ROOT",
    "LOG_CHANNEL_ID",
    "LOG_CHANNEL_INVITE",
    "INVITE_REQUIRED",
    "LOCK_ENABLED",
    "LOCK_STRICT",
    "SCHEDULER_SMALL_CHAT_THRESHOLD",
    "SCHEDULER_SMALL_MIN_INTERVAL_MIN",
    "SCHEDULER_SMALL_MAX_INTERVAL_MIN",
    "SCHEDULER_LARGE_MIN_INTERVAL_MIN",
    "SCHEDULER_LARGE_MAX_INTERVAL_MIN",
    "SCHEDULER_SKIP_BACKOFF_MIN_HOURS",
    "SCHEDULER_SKIP_BACKOFF_MAX_HOURS",
    "SCHEDULER_IDLE_SLEEP_MIN_SEC",
    "SCHEDULER_IDLE_SLEEP_MAX_SEC",
    "WORKER_HOURLY_CAP_MIN",
    "WORKER_HOURLY_CAP_MAX",
    "WORKER_DAILY_CAP",
    "WORKER_RISK_WINDOW_SEC",
    "WORKER_RISK_THRESHOLD",
    "WORKER_RISK_COOLDOWN_MIN_SEC",
    "WORKER_RISK_COOLDOWN_MAX_SEC",
    "MAX_ACTIVE_WORKERS",
    "ENGINE_RESTORE_ENABLED",
    "ENGINE_RESTORE_STAGGER_MIN_SEC",
    "ENGINE_RESTORE_STAGGER_MAX_SEC",
    "ENGINE_HEARTBEAT_SEC",
    "PM_RELAY_TO_LOG_CHANNEL",
    "PM_RELAY_FALLBACK_DM",
    "WELCOME_SOLVER_ENABLED",
    "WELCOME_SCAN_LIMIT",
    "WELCOME_SCAN_TIMEOUT_SEC",
    "WELCOME_RETRY_INTERVAL_SEC",
    "WELCOME_MAX_CLICK_ATTEMPTS",
    "WELCOME_ALLOW_SEND_IF_UNVERIFIED",
    "PYTHON_DOTENV_DISABLED",
}


def load_config_module(env: dict):
    previous = {k: os.environ.get(k) for k in ENV_KEYS}
    for key in ENV_KEYS:
        os.environ.pop(key, None)
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    os.environ.update(env)

    try:
        spec = importlib.util.spec_from_file_location("_test_core_config", CONFIG_PATH)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        for key in ENV_KEYS:
            os.environ.pop(key, None)
        for key, value in previous.items():
            if value is not None:
                os.environ[key] = value


class ConfigTests(unittest.TestCase):
    def test_parses_admin_ids_csv(self):
        cfg = load_config_module(
            {
                "API_ID": "1001",
                "API_HASH": "hash",
                "BOT_TOKEN": "123:token",
                "ADMIN_IDS": "10, 20,30",
            }
        )
        self.assertEqual(cfg.ADMIN_IDS, {10, 20, 30})

    def test_fallback_legacy_admin_id(self):
        cfg = load_config_module(
            {
                "API_ID": "1002",
                "API_HASH": "hash2",
                "BOT_TOKEN": "456:token",
                "ADMIN_ID": "77",
            }
        )
        self.assertEqual(cfg.ADMIN_IDS, {77})

    def test_missing_required_env_raises(self):
        with self.assertRaises(RuntimeError):
            load_config_module({"ADMIN_ID": "1"})


if __name__ == "__main__":
    unittest.main()

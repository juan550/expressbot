import os

from dotenv import load_dotenv


load_dotenv()


def _require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def _parse_int(name: str, value: str) -> int:
    try:
        return int(value)
    except Exception as exc:
        raise RuntimeError(f"Environment variable {name} must be integer, got: {value!r}") from exc


def _parse_admin_ids() -> set[int]:
    admin_ids: set[int] = set()
    raw = os.getenv("ADMIN_IDS", "")
    if raw.strip():
        for part in raw.split(","):
            item = part.strip()
            if item:
                admin_ids.add(_parse_int("ADMIN_IDS", item))

    legacy_admin = os.getenv("ADMIN_ID", "").strip()
    if legacy_admin:
        admin_ids.add(_parse_int("ADMIN_ID", legacy_admin))

    if not admin_ids:
        raise RuntimeError("Set ADMIN_IDS (or legacy ADMIN_ID) in environment")

    return admin_ids


def _parse_owner_ids() -> set[int]:
    owners: set[int] = set()
    raw = os.getenv("OWNER_IDS", "")
    if raw.strip():
        for part in raw.split(","):
            item = part.strip()
            if item:
                owners.add(_parse_int("OWNER_IDS", item))
    if not owners:
        owners = set(ADMIN_IDS)
    return owners


def _parse_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name, "")
    if not raw.strip():
        return default
    val = raw.strip().lower()
    return val in ("1", "true", "yes", "y", "on")


def _parse_int_env(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return int(default)
    return _parse_int(name, raw)


API_ID = _parse_int("API_ID", _require_env("API_ID"))
API_HASH = _require_env("API_HASH")
BOT_TOKEN = _require_env("BOT_TOKEN")

ADMIN_IDS = _parse_admin_ids()
ADMIN_ID = min(ADMIN_IDS)
OWNER_IDS = _parse_owner_ids()

DB_NAME = os.getenv("DB_NAME", "data/bot_database.db").strip() or "data/bot_database.db"
SESSIONS_DIR = os.getenv("SESSIONS_DIR", "data/sessions").strip() or "data/sessions"
LOG_CHANNEL_ID = os.getenv("LOG_CHANNEL_ID", "").strip()
LOG_CHANNEL_INVITE = os.getenv("LOG_CHANNEL_INVITE", "").strip()
INVITE_REQUIRED = _parse_bool("INVITE_REQUIRED", True)
LOCK_ENABLED = _parse_bool("LOCK_ENABLED", True)
LOCK_STRICT = _parse_bool("LOCK_STRICT", True)
USER_DATA_ROOT = os.getenv("USER_DATA_ROOT", "data/users").strip() or "data/users"

SCHEDULER_SMALL_CHAT_THRESHOLD = _parse_int_env("SCHEDULER_SMALL_CHAT_THRESHOLD", 80)
SCHEDULER_SMALL_MIN_INTERVAL_MIN = _parse_int_env("SCHEDULER_SMALL_MIN_INTERVAL_MIN", 45)
SCHEDULER_SMALL_MAX_INTERVAL_MIN = _parse_int_env("SCHEDULER_SMALL_MAX_INTERVAL_MIN", 90)
SCHEDULER_LARGE_MIN_INTERVAL_MIN = _parse_int_env("SCHEDULER_LARGE_MIN_INTERVAL_MIN", 60)
SCHEDULER_LARGE_MAX_INTERVAL_MIN = _parse_int_env("SCHEDULER_LARGE_MAX_INTERVAL_MIN", 120)
SCHEDULER_SKIP_BACKOFF_MIN_HOURS = _parse_int_env("SCHEDULER_SKIP_BACKOFF_MIN_HOURS", 2)
SCHEDULER_SKIP_BACKOFF_MAX_HOURS = _parse_int_env("SCHEDULER_SKIP_BACKOFF_MAX_HOURS", 6)
SCHEDULER_IDLE_SLEEP_MIN_SEC = _parse_int_env("SCHEDULER_IDLE_SLEEP_MIN_SEC", 3)
SCHEDULER_IDLE_SLEEP_MAX_SEC = _parse_int_env("SCHEDULER_IDLE_SLEEP_MAX_SEC", 10)
WORKER_HOURLY_CAP_MIN = _parse_int_env("WORKER_HOURLY_CAP_MIN", 20)
WORKER_HOURLY_CAP_MAX = _parse_int_env("WORKER_HOURLY_CAP_MAX", 30)
WORKER_DAILY_CAP = _parse_int_env("WORKER_DAILY_CAP", 120)
WORKER_RISK_WINDOW_SEC = _parse_int_env("WORKER_RISK_WINDOW_SEC", 1800)
WORKER_RISK_THRESHOLD = _parse_int_env("WORKER_RISK_THRESHOLD", 15)
WORKER_RISK_COOLDOWN_MIN_SEC = _parse_int_env("WORKER_RISK_COOLDOWN_MIN_SEC", 1800)
WORKER_RISK_COOLDOWN_MAX_SEC = _parse_int_env("WORKER_RISK_COOLDOWN_MAX_SEC", 5400)
MAX_ACTIVE_WORKERS = _parse_int_env("MAX_ACTIVE_WORKERS", 0)

ENGINE_RESTORE_ENABLED = _parse_bool("ENGINE_RESTORE_ENABLED", True)
ENGINE_RESTORE_STAGGER_MIN_SEC = _parse_int_env("ENGINE_RESTORE_STAGGER_MIN_SEC", 2)
ENGINE_RESTORE_STAGGER_MAX_SEC = _parse_int_env("ENGINE_RESTORE_STAGGER_MAX_SEC", 10)
ENGINE_HEARTBEAT_SEC = _parse_int_env("ENGINE_HEARTBEAT_SEC", 15)
PM_RELAY_TO_LOG_CHANNEL = _parse_bool("PM_RELAY_TO_LOG_CHANNEL", True)
PM_RELAY_FALLBACK_DM = _parse_bool("PM_RELAY_FALLBACK_DM", True)
WELCOME_SOLVER_ENABLED = _parse_bool("WELCOME_SOLVER_ENABLED", True)
WELCOME_SCAN_LIMIT = _parse_int_env("WELCOME_SCAN_LIMIT", 40)
WELCOME_SCAN_TIMEOUT_SEC = _parse_int_env("WELCOME_SCAN_TIMEOUT_SEC", 90)
WELCOME_RETRY_INTERVAL_SEC = _parse_int_env("WELCOME_RETRY_INTERVAL_SEC", 5)
WELCOME_MAX_CLICK_ATTEMPTS = _parse_int_env("WELCOME_MAX_CLICK_ATTEMPTS", 3)
WELCOME_ALLOW_SEND_IF_UNVERIFIED = _parse_bool("WELCOME_ALLOW_SEND_IF_UNVERIFIED", True)

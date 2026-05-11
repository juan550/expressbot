import sqlite3
import time
import random
import threading

_UNSET = object()

class Database:
    def __init__(self, db_name="bot.db"):
        # Збільшено timeout до 30 секунд
        self.conn = sqlite3.connect(db_name, check_same_thread=False, timeout=30)
        self.cursor = self.conn.cursor()
        self.lock = threading.RLock()

        # Вмикаємо WAL-режим (обов'язково для багатопоточності)
        try:
            self.cursor.execute("PRAGMA journal_mode=WAL")
            self.cursor.execute("PRAGMA synchronous=NORMAL")
            self.conn.commit()
        except Exception:
            pass

        self.create_tables()
        self.migrate_proxies()
        self.migrate_join_mode()
        self.init_pm_tables()
        self.init_pm_blacklist()
        self.init_group_tables()
        self.init_multi_tenant_schema()

    def commit_safe(self):
        retries = 5
        while retries > 0:
            try:
                self.conn.commit()
                return True
            except sqlite3.OperationalError as e:
                if "locked" in str(e).lower():
                    retries -= 1
                    time.sleep(random.uniform(0.1, 0.5))
                else:
                    print(f"DB Error: {e}")
                    raise
        print("❌ DB Commit Failed after retries")
        return False

    def execute_read_one(self, sql, params=()):
        with self.lock:
            cur = self.conn.execute(sql, params)
            return cur.fetchone()

    def execute_read_all(self, sql, params=()):
        with self.lock:
            cur = self.conn.execute(sql, params)
            return cur.fetchall()

    def execute_write(self, sql, params=(), commit=True):
        with self.lock:
            cur = self.conn.execute(sql, params)
            if commit:
                self.commit_safe()
            return cur.rowcount

    def executemany_write(self, sql, rows, commit=True):
        with self.lock:
            cur = self.conn.executemany(sql, rows)
            if commit:
                self.commit_safe()
            return cur.rowcount

    def _table_exists(self, table_name):
        row = self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
            (table_name,),
        ).fetchone()
        return bool(row)

    def _table_columns(self, table_name):
        if not self._table_exists(table_name):
            return set()
        rows = self.conn.execute(f"PRAGMA table_info({table_name})").fetchall()
        return set([r[1] for r in rows])

    def _get_default_user_id(self):
        row = self.conn.execute("SELECT MIN(user_id) FROM users").fetchone()
        if row and row[0]:
            return int(row[0])
        return 0

    def create_tables(self):
        # Користувачі
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                leads_count INTEGER DEFAULT 0,
                sent_messages INTEGER DEFAULT 0
            )
        """)

        try:
            self.cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS global_pm_settings (
                    user_id INTEGER PRIMARY KEY,
                    content_text TEXT,
                    content_photo TEXT,
                    parse_model TEXT,
                    parse_bg TEXT,
                    parse_pattern TEXT
                )
                """
            )
        except Exception:
            pass

        # Акаунти (Додано status і status_reason)
        # status: active, floodwait, dead, restricted
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS accounts (
                phone TEXT PRIMARY KEY,
                user_id INTEGER,
                session_file TEXT,
                api_id INTEGER,
                api_hash TEXT,
                username TEXT,
                name TEXT DEFAULT NULL,
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                status TEXT DEFAULT 'active',
                status_reason TEXT DEFAULT NULL,
                next_action_time INTEGER DEFAULT 0,
                tg_id INTEGER DEFAULT NULL,
                last_action_time INTEGER DEFAULT 0,
                daily_sent_count INTEGER DEFAULT 0,
                last_reset_day INTEGER DEFAULT 0
            )
        """)
        # Проєкти (Папки)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS folders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                name TEXT,
                content_text TEXT,
                content_photo TEXT,
                content_message_id INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                forward_ref TEXT DEFAULT NULL,
                dist_mode INTEGER DEFAULT 0,
                project_type TEXT DEFAULT 'group'
            )
        """)
        # Групи в проєктах
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS folder_chats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                folder_id INTEGER,
                title TEXT,
                link TEXT,
                participants_count INTEGER,
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_special BOOLEAN DEFAULT 0,
                special_message_id INTEGER DEFAULT NULL,
                special_timer_seconds INTEGER DEFAULT 900,
                next_run_time INTEGER DEFAULT 0,
                last_worker TEXT DEFAULT NULL,
                banned_workers TEXT DEFAULT NULL,
                special_text TEXT DEFAULT NULL,
                chat_id INTEGER DEFAULT NULL,
                tg_id INTEGER DEFAULT NULL,
                FOREIGN KEY(folder_id) REFERENCES folders(id)
            )
        """)
        # Прив'язка акаунтів до папок
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS folder_accounts (
                folder_id INTEGER,
                account_phone TEXT,
                PRIMARY KEY (folder_id, account_phone)
            )
        """)
        # Шаблони (НОВЕ)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS templates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                name TEXT,
                content_text TEXT,
                content_photo TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Міграція для старих баз (якщо файл БД вже існує)
        try:
            self.cursor.execute("ALTER TABLE accounts ADD COLUMN name TEXT DEFAULT NULL")
        except Exception:
            pass

        # ПАТЧ: Додаємо forward_ref для справжніх репостів (username:message_id)
        try:
            self.cursor.execute("ALTER TABLE folders ADD COLUMN forward_ref TEXT DEFAULT NULL")
        except Exception:
            pass

        try:
            self.cursor.execute("ALTER TABLE folders ADD COLUMN dist_mode INTEGER DEFAULT 0")
        except Exception:
            pass

        try:
            self.cursor.execute("ALTER TABLE folders ADD COLUMN project_type TEXT DEFAULT 'group'")
        except Exception:
            pass

        try:
            self.cursor.execute("ALTER TABLE folders ADD COLUMN parse_model TEXT")
        except Exception:
            pass

        try:
            self.cursor.execute("ALTER TABLE folders ADD COLUMN parse_bg TEXT")
        except Exception:
            pass

        try:
            self.cursor.execute("ALTER TABLE folders ADD COLUMN parse_pattern TEXT")
        except Exception:
            pass

        try:
            self.cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS pm_leads (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    folder_id INTEGER,
                    username TEXT,
                    status TEXT DEFAULT 'pending',
                    UNIQUE(folder_id, username)
                )
                """
            )
        except Exception:
            pass

        try:
            self.cursor.execute("ALTER TABLE pm_leads ADD COLUMN added_at INTEGER")
        except Exception:
            pass

        # ПАТЧ: Додаємо колонки для розумного вибору воркера
        try:
            self.cursor.execute("ALTER TABLE accounts ADD COLUMN last_action_time INTEGER DEFAULT 0")
        except Exception:
            pass

        try:
            self.cursor.execute("ALTER TABLE accounts ADD COLUMN daily_sent_count INTEGER DEFAULT 0")
        except Exception:
            pass

        try:
            self.cursor.execute("ALTER TABLE accounts ADD COLUMN last_reset_day INTEGER DEFAULT 0")
        except Exception:
            pass

        # tg_id потрібен для anti-ladder (перевірка, чи останнє повідомлення наше)
        try:
            self.cursor.execute("ALTER TABLE accounts ADD COLUMN tg_id INTEGER DEFAULT NULL")
        except Exception:
            pass

        # ПАТЧ: Додаємо колонку special_text, якщо її немає
        try:
            self.cursor.execute("ALTER TABLE folder_chats ADD COLUMN special_text TEXT DEFAULT NULL")
        except Exception:
            pass

        try:
            self.cursor.execute("ALTER TABLE folder_chats ADD COLUMN chat_id INTEGER DEFAULT NULL")
        except Exception:
            pass

        try:
            self.cursor.execute("ALTER TABLE folder_chats ADD COLUMN tg_id INTEGER DEFAULT NULL")
        except Exception:
            pass

        try:
            self.cursor.execute(
                "UPDATE folder_chats SET tg_id = chat_id WHERE tg_id IS NULL AND chat_id IS NOT NULL"
            )
        except Exception:
            pass

        try:
            self.cursor.execute(
                "UPDATE folder_chats SET chat_id = tg_id WHERE chat_id IS NULL AND tg_id IS NOT NULL"
            )
        except Exception:
            pass

        try:
            self.cursor.execute("ALTER TABLE folder_chats ADD COLUMN status TEXT DEFAULT NULL")
        except Exception:
            pass

        try:
            self.cursor.execute(
                """
                UPDATE folder_chats
                SET status = 'invalid'
                WHERE COALESCE(status, '') = ''
                  AND (
                        (chat_id IS NOT NULL AND ABS(CAST(chat_id AS INTEGER)) < 10000000)
                     OR (tg_id   IS NOT NULL AND ABS(CAST(tg_id   AS INTEGER)) < 10000000)
                  )
                """
            )
        except Exception:
            pass

        # ПАТЧ: Ролі для системи Гарячого Резерву
        try:
            self.cursor.execute("ALTER TABLE accounts ADD COLUMN role TEXT DEFAULT 'core'")
        except Exception:
            pass
        self.commit_safe()

    def init_multi_tenant_schema(self):
        with self.lock:
            self._migrate_users_schema()
            self._migrate_accounts_schema()
            self._migrate_folder_accounts_schema()
            self._migrate_worker_chat_status_schema()
            self._migrate_pm_blacklist_schema()
            self._migrate_pm_leads_schema()

            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS invites (
                    code TEXT PRIMARY KEY,
                    created_by INTEGER NOT NULL,
                    created_at INTEGER NOT NULL,
                    expires_at INTEGER,
                    uses_limit INTEGER NOT NULL DEFAULT 1,
                    uses_count INTEGER NOT NULL DEFAULT 0,
                    revoked INTEGER NOT NULL DEFAULT 0,
                    used_by INTEGER,
                    used_at INTEGER
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS account_locks (
                    account_id INTEGER PRIMARY KEY,
                    locked_by_user_id INTEGER NOT NULL,
                    lock_token TEXT NOT NULL,
                    acquired_at INTEGER NOT NULL
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS engine_runtime_state (
                    user_id INTEGER NOT NULL,
                    project_id INTEGER NOT NULL,
                    engine_kind TEXT NOT NULL,
                    desired_running INTEGER NOT NULL DEFAULT 0,
                    runtime_status TEXT NOT NULL DEFAULT 'stopped',
                    last_heartbeat INTEGER NOT NULL DEFAULT 0,
                    last_started_at INTEGER,
                    last_stopped_at INTEGER,
                    last_exit_reason TEXT,
                    last_error TEXT,
                    run_token TEXT,
                    updated_at INTEGER NOT NULL,
                    PRIMARY KEY (user_id, project_id, engine_kind)
                )
                """
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_accounts_user_phone ON accounts(user_id, phone)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_accounts_status_next ON accounts(status, next_action_time)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_folder_accounts_folder ON folder_accounts(folder_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_pm_leads_user_status ON pm_leads(user_id, status)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_engine_runtime_restore ON engine_runtime_state(engine_kind, desired_running, runtime_status, last_heartbeat)"
            )
            self.commit_safe()

    def _migrate_users_schema(self):
        cols = self._table_columns("users")
        if "role" not in cols:
            self.conn.execute("ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'user'")
        if "status" not in cols:
            self.conn.execute("ALTER TABLE users ADD COLUMN status TEXT DEFAULT 'active'")
        if "invited_by" not in cols:
            self.conn.execute("ALTER TABLE users ADD COLUMN invited_by INTEGER")
        if "access_granted_at" not in cols:
            self.conn.execute("ALTER TABLE users ADD COLUMN access_granted_at INTEGER")
        if "invite_code_used" not in cols:
            self.conn.execute("ALTER TABLE users ADD COLUMN invite_code_used TEXT")

        self.conn.execute("UPDATE users SET role='user' WHERE COALESCE(role, '')=''")
        self.conn.execute(
            "UPDATE users SET status='active' WHERE COALESCE(status, '')=''"
        )
        self.conn.execute(
            "UPDATE users SET access_granted_at=CAST(strftime('%s','now') AS INTEGER) "
            "WHERE status='active' AND COALESCE(access_granted_at, 0)=0"
        )

    def _migrate_accounts_schema(self):
        if not self._table_exists("accounts"):
            return

        info = self.conn.execute("PRAGMA table_info(accounts)").fetchall()
        cols = [row[1] for row in info]
        has_id = "id" in cols
        phone_is_pk = any(row[1] == "phone" and int(row[5] or 0) > 0 for row in info)

        if has_id and not phone_is_pk:
            return

        cur = self.conn.execute("SELECT * FROM accounts")
        rows = cur.fetchall()
        old_cols = [d[0] for d in cur.description] if cur.description else []

        self.conn.execute("ALTER TABLE accounts RENAME TO accounts_old")
        self.conn.execute(
            """
            CREATE TABLE accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL DEFAULT 0,
                phone TEXT NOT NULL,
                session_file TEXT,
                api_id INTEGER,
                api_hash TEXT,
                username TEXT,
                name TEXT DEFAULT NULL,
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                status TEXT DEFAULT 'active',
                status_reason TEXT DEFAULT NULL,
                next_action_time INTEGER DEFAULT 0,
                tg_id INTEGER DEFAULT NULL,
                last_action_time INTEGER DEFAULT 0,
                daily_sent_count INTEGER DEFAULT 0,
                last_reset_day INTEGER DEFAULT 0,
                proxy_type TEXT DEFAULT 'socks5',
                proxy_ip TEXT,
                proxy_port INTEGER,
                proxy_user TEXT,
                proxy_pass TEXT,
                role TEXT DEFAULT 'core',
                UNIQUE(user_id, phone)
            )
            """
        )

        default_user = self._get_default_user_id()
        for row in rows:
            data = dict(zip(old_cols, row))
            phone = data.get("phone")
            if not phone:
                continue
            user_id = int(data.get("user_id") or default_user or 0)
            self.conn.execute(
                """
                INSERT OR IGNORE INTO accounts (
                    user_id, phone, session_file, api_id, api_hash, username, name, added_at,
                    status, status_reason, next_action_time, tg_id, last_action_time, daily_sent_count,
                    last_reset_day, proxy_type, proxy_ip, proxy_port, proxy_user, proxy_pass, role
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    phone,
                    data.get("session_file"),
                    data.get("api_id"),
                    data.get("api_hash"),
                    data.get("username"),
                    data.get("name"),
                    data.get("added_at"),
                    data.get("status") or "active",
                    data.get("status_reason"),
                    int(data.get("next_action_time") or 0),
                    data.get("tg_id"),
                    int(data.get("last_action_time") or 0),
                    int(data.get("daily_sent_count") or 0),
                    int(data.get("last_reset_day") or 0),
                    data.get("proxy_type") or "socks5",
                    data.get("proxy_ip"),
                    data.get("proxy_port"),
                    data.get("proxy_user"),
                    data.get("proxy_pass"),
                    data.get("role") or "core",
                ),
            )

        self.conn.execute("DROP TABLE accounts_old")

    def _migrate_folder_accounts_schema(self):
        if not self._table_exists("folder_accounts"):
            self.conn.execute(
                """
                CREATE TABLE folder_accounts (
                    folder_id INTEGER,
                    account_id INTEGER,
                    account_phone TEXT,
                    PRIMARY KEY (folder_id, account_id)
                )
                """
            )
            return

        cols = self._table_columns("folder_accounts")
        if "account_id" in cols and "account_phone" in cols:
            return

        cur = self.conn.execute("SELECT * FROM folder_accounts")
        rows = cur.fetchall()
        old_cols = [d[0] for d in cur.description] if cur.description else []

        self.conn.execute("ALTER TABLE folder_accounts RENAME TO folder_accounts_old")
        self.conn.execute(
            """
            CREATE TABLE folder_accounts (
                folder_id INTEGER,
                account_id INTEGER,
                account_phone TEXT,
                PRIMARY KEY (folder_id, account_id)
            )
            """
        )

        for row in rows:
            data = dict(zip(old_cols, row))
            folder_id = int(data.get("folder_id") or 0)
            if folder_id <= 0:
                continue

            account_id = data.get("account_id")
            phone = data.get("account_phone")

            if not account_id and phone:
                owner_row = self.conn.execute(
                    "SELECT user_id FROM folders WHERE id=?",
                    (folder_id,),
                ).fetchone()
                owner_id = int(owner_row[0]) if owner_row and owner_row[0] is not None else None

                if owner_id is not None:
                    acc_row = self.conn.execute(
                        "SELECT id FROM accounts WHERE user_id=? AND phone=? LIMIT 1",
                        (owner_id, phone),
                    ).fetchone()
                else:
                    acc_row = None

                if not acc_row:
                    acc_row = self.conn.execute(
                        "SELECT id FROM accounts WHERE phone=? ORDER BY id ASC LIMIT 1",
                        (phone,),
                    ).fetchone()
                account_id = acc_row[0] if acc_row else None

            if account_id and not phone:
                p = self.conn.execute(
                    "SELECT phone FROM accounts WHERE id=?",
                    (int(account_id),),
                ).fetchone()
                phone = p[0] if p else None

            if not account_id:
                continue
            self.conn.execute(
                "INSERT OR IGNORE INTO folder_accounts (folder_id, account_id, account_phone) VALUES (?, ?, ?)",
                (folder_id, int(account_id), phone),
            )

        self.conn.execute("DROP TABLE folder_accounts_old")

    def _migrate_worker_chat_status_schema(self):
        if not self._table_exists("worker_chat_status"):
            self.conn.execute(
                """
                CREATE TABLE worker_chat_status (
                    account_id INTEGER,
                    phone TEXT,
                    chat_id INTEGER,
                    status TEXT,
                    timeout_until INTEGER DEFAULT 0,
                    PRIMARY KEY (account_id, chat_id)
                )
                """
            )
            return

        cols = self._table_columns("worker_chat_status")
        if "account_id" in cols and "phone" in cols:
            return

        cur = self.conn.execute("SELECT * FROM worker_chat_status")
        rows = cur.fetchall()
        old_cols = [d[0] for d in cur.description] if cur.description else []

        self.conn.execute("ALTER TABLE worker_chat_status RENAME TO worker_chat_status_old")
        self.conn.execute(
            """
            CREATE TABLE worker_chat_status (
                account_id INTEGER,
                phone TEXT,
                chat_id INTEGER,
                status TEXT,
                timeout_until INTEGER DEFAULT 0,
                PRIMARY KEY (account_id, chat_id)
            )
            """
        )

        for row in rows:
            data = dict(zip(old_cols, row))
            chat_id = int(data.get("chat_id") or 0)
            if chat_id == 0:
                continue
            phone = data.get("phone")
            account_id = data.get("account_id")
            if not account_id and phone:
                acc_row = self.conn.execute(
                    "SELECT id FROM accounts WHERE phone=? ORDER BY id ASC LIMIT 1",
                    (phone,),
                ).fetchone()
                account_id = acc_row[0] if acc_row else None
            if not account_id:
                continue
            self.conn.execute(
                "INSERT OR IGNORE INTO worker_chat_status (account_id, phone, chat_id, status, timeout_until) VALUES (?, ?, ?, ?, ?)",
                (
                    int(account_id),
                    phone,
                    chat_id,
                    data.get("status"),
                    int(data.get("timeout_until") or 0),
                ),
            )

        self.conn.execute("DROP TABLE worker_chat_status_old")

    def _migrate_pm_blacklist_schema(self):
        cols = self._table_columns("pm_blacklist")
        if not cols:
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS pm_blacklist (
                    user_id INTEGER,
                    username TEXT,
                    added_at INTEGER,
                    PRIMARY KEY (user_id, username)
                )
                """
            )
            return

        if "user_id" in cols:
            return

        cur = self.conn.execute("SELECT username, added_at FROM pm_blacklist")
        rows = cur.fetchall()
        default_user = self._get_default_user_id()

        self.conn.execute("ALTER TABLE pm_blacklist RENAME TO pm_blacklist_old")
        self.conn.execute(
            """
            CREATE TABLE pm_blacklist (
                user_id INTEGER,
                username TEXT,
                added_at INTEGER,
                PRIMARY KEY (user_id, username)
            )
            """
        )
        for username, added_at in rows:
            self.conn.execute(
                "INSERT OR IGNORE INTO pm_blacklist (user_id, username, added_at) VALUES (?, ?, ?)",
                (default_user, username, int(added_at or 0)),
            )
        self.conn.execute("DROP TABLE pm_blacklist_old")

    def _migrate_pm_leads_schema(self):
        cols = self._table_columns("pm_leads")
        if not cols:
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS pm_leads (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    folder_id INTEGER,
                    username TEXT,
                    status TEXT DEFAULT 'pending',
                    added_at INTEGER,
                    UNIQUE(user_id, username)
                )
                """
            )
            return

        if "user_id" in cols:
            return

        cur = self.conn.execute("SELECT id, folder_id, username, status, added_at FROM pm_leads")
        rows = cur.fetchall()
        default_user = self._get_default_user_id()

        self.conn.execute("ALTER TABLE pm_leads RENAME TO pm_leads_old")
        self.conn.execute(
            """
            CREATE TABLE pm_leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                folder_id INTEGER,
                username TEXT,
                status TEXT DEFAULT 'pending',
                added_at INTEGER,
                UNIQUE(user_id, username)
            )
            """
        )

        for old_id, folder_id, username, status, added_at in rows:
            owner_row = self.conn.execute(
                "SELECT user_id FROM folders WHERE id=?",
                (folder_id,),
            ).fetchone()
            owner_id = int(owner_row[0]) if owner_row and owner_row[0] is not None else default_user
            self.conn.execute(
                "INSERT OR IGNORE INTO pm_leads (id, user_id, folder_id, username, status, added_at) VALUES (?, ?, ?, ?, ?, ?)",
                (old_id, owner_id, folder_id, username, status or "pending", int(added_at or 0)),
            )

        self.conn.execute("DROP TABLE pm_leads_old")

    def init_group_tables(self):
        with self.lock:
            try:
                self.cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS worker_chat_status (
                        account_id INTEGER,
                        phone TEXT,
                        chat_id INTEGER,
                        status TEXT,
                        timeout_until INTEGER DEFAULT 0,
                        PRIMARY KEY (account_id, chat_id)
                    )
                    """
                )
            except Exception:
                pass

            try:
                self.cursor.execute("ALTER TABLE folder_chats ADD COLUMN timeout_until INTEGER DEFAULT 0")
            except Exception:
                pass

            try:
                self.cursor.execute(
                    "UPDATE folder_chats SET status='active' WHERE COALESCE(status, '') = ''"
                )
            except Exception:
                pass

            # One-time recovery: повертаємо старі "trash"-статуси назад в активні.
            # В Matrix-логіці групи не видаляються і не переносяться в сміття.
            try:
                self.cursor.execute(
                    """
                    UPDATE folder_chats
                    SET status='active', timeout_until=0
                    WHERE status IN ('forbidden', 'dead_chat', 'invalid', 'invalid_link')
                    """
                )
            except Exception:
                pass

            self.commit_safe()

    def mark_chat_global(self, chat_id, status, timeout=0):
        with self.lock:
            try:
                self.cursor.execute(
                    "UPDATE folder_chats SET status=?, timeout_until=? WHERE id=?",
                    (status, int(timeout or 0), int(chat_id)),
                )
            except Exception:
                return
            self.commit_safe()

    def mark_worker_chat_status(self, phone, chat_id, status, timeout=0, user_id=None):
        account_id = None
        if isinstance(phone, int):
            account_id = int(phone)
            phone_text = None
        else:
            phone_text = phone
            if user_id is not None:
                row = self.execute_read_one(
                    "SELECT id FROM accounts WHERE user_id=? AND phone=? LIMIT 1",
                    (user_id, phone),
                )
            else:
                row = self.execute_read_one(
                    "SELECT id FROM accounts WHERE phone=? ORDER BY id ASC LIMIT 1",
                    (phone,),
                )
            account_id = int(row[0]) if row else None

        if account_id is None:
            return
        with self.lock:
            try:
                self.cursor.execute(
                    """
                    INSERT INTO worker_chat_status (account_id, phone, chat_id, status, timeout_until)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(account_id, chat_id) DO UPDATE SET
                        status=excluded.status,
                        timeout_until=excluded.timeout_until
                    """,
                    (int(account_id), phone_text, int(chat_id), status, int(timeout or 0)),
                )
            except Exception:
                return
            self.commit_safe()

    def get_valid_chats_for_worker(self, folder_id, phone, user_id=None):
        if user_id is not None:
            row = self.execute_read_one(
                "SELECT id FROM accounts WHERE user_id=? AND phone=? LIMIT 1",
                (user_id, phone),
            )
        else:
            row = self.execute_read_one(
                "SELECT id FROM accounts WHERE phone=? ORDER BY id ASC LIMIT 1",
                (phone,),
            )
        account_id = int(row[0]) if row else None
        if account_id is None:
            return []

        current_time = int(time.time())
        with self.lock:
            return self.cursor.execute(
                """
                SELECT fc.id, fc.link, fc.tg_id
                FROM folder_chats fc
                WHERE fc.folder_id = ?
                  AND fc.status IN ('active', 'slow_mode')
                  AND (COALESCE(fc.timeout_until, 0) = 0 OR COALESCE(fc.timeout_until, 0) < ?)
                  AND fc.id NOT IN (
                      SELECT chat_id FROM worker_chat_status
                      WHERE account_id = ? AND (status = 'banned' OR COALESCE(timeout_until, 0) > ?)
                  )
                """,
                (folder_id, current_time, int(account_id), current_time),
            ).fetchall()

    def get_group_stats(self, folder_id):
        stats = {"total": 0, "active": 0, "quarantine": 0, "premium": 0, "dead": 0}
        current_time = int(time.time())

        with self.lock:
            rows = self.cursor.execute(
                "SELECT COALESCE(status, 'active'), COALESCE(timeout_until, 0) FROM folder_chats WHERE folder_id=?",
                (folder_id,),
            ).fetchall()

        for status, timeout in rows:
            stats["total"] += 1
            if status == "active":
                stats["active"] += 1
            elif status == "slow_mode":
                if int(timeout or 0) > current_time:
                    stats["quarantine"] += 1
                else:
                    stats["active"] += 1
            elif status == "premium_only":
                stats["premium"] += 1
            elif status == "dead_link":
                stats["dead"] += 1

        return stats

    def init_pm_blacklist(self):
        try:
            self.cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS pm_blacklist (
                    user_id INTEGER,
                    username TEXT,
                    added_at INTEGER
                )
                """
            )
        except Exception:
            pass
        self.commit_safe()

    def is_pm_sent(self, user_id, username):
        clean_user = (
            (username or "")
            .replace("https://t.me/", "")
            .replace("http://t.me/", "")
            .replace("@", "")
            .strip()
            .lower()
        )
        if not clean_user:
            return False
        row = self.cursor.execute(
            "SELECT username FROM pm_blacklist WHERE user_id = ? AND LOWER(username) = ?",
            (user_id, clean_user),
        ).fetchone()
        return bool(row)

    def mark_pm_sent(self, user_id, username):
        clean_user = (
            (username or "")
            .replace("https://t.me/", "")
            .replace("http://t.me/", "")
            .replace("@", "")
            .strip()
            .lower()
        )
        if not clean_user:
            return
        try:
            self.cursor.execute(
                "INSERT OR IGNORE INTO pm_blacklist (user_id, username, added_at) VALUES (?, ?, ?)",
                (user_id, clean_user, int(time.time())),
            )
            self.commit_safe()
        except Exception:
            pass

    def get_pm_blacklist_count(self, user_id):
        try:
            return self.cursor.execute(
                "SELECT COUNT(*) FROM pm_blacklist WHERE user_id = ?",
                (user_id,),
            ).fetchone()[0]
        except Exception:
            return 0

    def init_pm_tables(self):
        try:
            self.cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS pm_leads (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    folder_id INTEGER,
                    username TEXT,
                    status TEXT DEFAULT 'pending',
                    added_at INTEGER
                )
                """
            )
        except Exception:
            pass

        try:
            self.cursor.execute("ALTER TABLE pm_leads ADD COLUMN added_at INTEGER")
        except Exception:
            pass

        try:
            self.cursor.execute("ALTER TABLE pm_leads ADD COLUMN user_id INTEGER")
        except Exception:
            pass

        self.commit_safe()

    def add_pm_lead(self, p_id, username, user_id=None):
        clean_user = (
            (username or "")
            .replace("https://t.me/", "")
            .replace("http://t.me/", "")
            .replace("@", "")
            .strip()
        )
        clean_user = clean_user.lower()
        if not clean_user:
            return False

        if user_id is None:
            owner_row = self.cursor.execute(
                "SELECT user_id FROM folders WHERE id=?",
                (p_id,),
            ).fetchone()
            user_id = owner_row[0] if owner_row else None

        if user_id is None:
            return False

        exists = self.cursor.execute(
            "SELECT id FROM pm_leads WHERE user_id = ? AND username = ?",
            (user_id, clean_user),
        ).fetchone()
        if exists:
            return False

        self.cursor.execute(
            "INSERT OR IGNORE INTO pm_leads (user_id, folder_id, username, added_at) VALUES (?, ?, ?, ?)",
            (user_id, p_id, clean_user, int(time.time())),
        )
        self.commit_safe()
        return bool(self.cursor.rowcount)

    def get_pending_pm_lead(self, p_id, user_id=None):
        if user_id is None:
            owner_row = self.cursor.execute(
                "SELECT user_id FROM folders WHERE id=?",
                (p_id,),
            ).fetchone()
            user_id = owner_row[0] if owner_row else None
        if user_id is None:
            return None
        return self.cursor.execute(
            "SELECT id, username FROM pm_leads WHERE user_id = ? AND folder_id = ? AND status = 'pending' LIMIT 1",
            (user_id, p_id),
        ).fetchone()

    def update_pm_lead_status(self, lead_id, status):
        self.cursor.execute("UPDATE pm_leads SET status = ? WHERE id = ?", (status, lead_id))
        self.commit_safe()

    def get_sent_leads_count(self, p_id, user_id=None):
        if user_id is None:
            owner_row = self.cursor.execute(
                "SELECT user_id FROM folders WHERE id=?",
                (p_id,),
            ).fetchone()
            user_id = owner_row[0] if owner_row else None
        if user_id is None:
            return 0
        return self.cursor.execute(
            "SELECT COUNT(*) FROM pm_leads WHERE user_id = ? AND folder_id = ? AND status = 'sent'",
            (user_id, p_id),
        ).fetchone()[0]

    # --- USERS ---
    def add_user(self, user_id, username, role="user", status="pending", invited_by=None, invite_code_used=None):
        self.cursor.execute(
            """
            INSERT INTO users (user_id, username, role, status, invited_by, invite_code_used, access_granted_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username=excluded.username
            """,
            (
                user_id,
                username,
                role,
                status,
                invited_by,
                invite_code_used,
                int(time.time()) if status == "active" else None,
            ),
        )
        self.commit_safe()

    def get_user(self, user_id):
        return self.execute_read_one(
            "SELECT user_id, username, role, status, invited_by, access_granted_at, invite_code_used FROM users WHERE user_id=?",
            (user_id,),
        )

    def is_user_active(self, user_id):
        row = self.execute_read_one("SELECT status FROM users WHERE user_id=?", (user_id,))
        return bool(row and row[0] == "active")

    def get_user_role(self, user_id):
        row = self.execute_read_one("SELECT role FROM users WHERE user_id=?", (user_id,))
        return row[0] if row and row[0] else None

    def set_user_status(self, user_id, status):
        now_ts = int(time.time()) if status == "active" else None
        self.execute_write(
            "UPDATE users SET status=?, access_granted_at=COALESCE(access_granted_at, ?) WHERE user_id=?",
            (status, now_ts, user_id),
        )

    def set_user_role(self, user_id, role):
        self.execute_write("UPDATE users SET role=? WHERE user_id=?", (role, user_id))

    def increment_sent(self, user_id):
        self.cursor.execute("UPDATE users SET sent_messages = sent_messages + 1 WHERE user_id = ?", (user_id,))
        self.commit_safe()

    def increment_leads(self, user_id):
        self.cursor.execute("UPDATE users SET leads_count = leads_count + 1 WHERE user_id = ?", (user_id,))
        self.commit_safe()

    def get_stats(self, user_id):
        return self.cursor.execute("SELECT sent_messages, leads_count FROM users WHERE user_id = ?", (user_id,)).fetchone()

    def list_users(self):
        return self.execute_read_all(
            "SELECT user_id, username, role, status, joined_at, access_granted_at FROM users ORDER BY joined_at DESC"
        )

    # --- ENGINE RUNTIME STATE ---
    def set_engine_desired_state(self, user_id, project_id, engine_kind, desired_running):
        now_ts = int(time.time())
        desired = 1 if int(desired_running) else 0
        with self.lock:
            self.conn.execute(
                """
                INSERT INTO engine_runtime_state (
                    user_id, project_id, engine_kind, desired_running, runtime_status,
                    last_heartbeat, updated_at
                )
                VALUES (?, ?, ?, ?, 'stopped', 0, ?)
                ON CONFLICT(user_id, project_id, engine_kind)
                DO UPDATE SET desired_running=excluded.desired_running, updated_at=excluded.updated_at
                """,
                (int(user_id), int(project_id), str(engine_kind), desired, now_ts),
            )
            self.commit_safe()

    def mark_engine_starting(self, user_id, project_id, engine_kind, run_token):
        now_ts = int(time.time())
        with self.lock:
            self.conn.execute(
                """
                INSERT INTO engine_runtime_state (
                    user_id, project_id, engine_kind, desired_running, runtime_status,
                    last_heartbeat, last_started_at, run_token, updated_at, last_error
                )
                VALUES (?, ?, ?, 1, 'starting', ?, ?, ?, ?, NULL)
                ON CONFLICT(user_id, project_id, engine_kind)
                DO UPDATE SET
                    desired_running=1,
                    runtime_status='starting',
                    last_heartbeat=excluded.last_heartbeat,
                    last_started_at=excluded.last_started_at,
                    run_token=excluded.run_token,
                    updated_at=excluded.updated_at,
                    last_error=NULL
                """,
                (int(user_id), int(project_id), str(engine_kind), now_ts, now_ts, str(run_token), now_ts),
            )
            self.commit_safe()

    def mark_engine_running(self, user_id, project_id, engine_kind, run_token):
        now_ts = int(time.time())
        with self.lock:
            self.conn.execute(
                """
                UPDATE engine_runtime_state
                SET runtime_status='running',
                    desired_running=1,
                    last_heartbeat=?,
                    updated_at=?,
                    last_error=NULL
                WHERE user_id=? AND project_id=? AND engine_kind=? AND run_token=?
                """,
                (now_ts, now_ts, int(user_id), int(project_id), str(engine_kind), str(run_token)),
            )
            self.commit_safe()

    def touch_engine_heartbeat(self, user_id, project_id, engine_kind, run_token):
        now_ts = int(time.time())
        with self.lock:
            self.conn.execute(
                """
                UPDATE engine_runtime_state
                SET last_heartbeat=?, updated_at=?
                WHERE user_id=? AND project_id=? AND engine_kind=? AND run_token=?
                """,
                (now_ts, now_ts, int(user_id), int(project_id), str(engine_kind), str(run_token)),
            )
            self.commit_safe()

    def mark_engine_stopped(self, user_id, project_id, engine_kind, run_token, reason=None, error=None):
        now_ts = int(time.time())
        status = "error" if error else "stopped"
        with self.lock:
            if run_token:
                cur = self.conn.execute(
                    """
                    UPDATE engine_runtime_state
                    SET runtime_status=?,
                        last_stopped_at=?,
                        last_exit_reason=?,
                        last_error=?,
                        updated_at=?
                    WHERE user_id=? AND project_id=? AND engine_kind=?
                      AND (run_token=? OR run_token IS NULL)
                    """,
                    (
                        status,
                        now_ts,
                        reason,
                        (str(error)[:700] if error else None),
                        now_ts,
                        int(user_id),
                        int(project_id),
                        str(engine_kind),
                        str(run_token),
                    ),
                )
                if cur.rowcount == 0:
                    self.conn.execute(
                        """
                        UPDATE engine_runtime_state
                        SET runtime_status=?,
                            last_stopped_at=?,
                            last_exit_reason=?,
                            last_error=?,
                            updated_at=?
                        WHERE user_id=? AND project_id=? AND engine_kind=?
                        """,
                        (
                            status,
                            now_ts,
                            reason,
                            (str(error)[:700] if error else None),
                            now_ts,
                            int(user_id),
                            int(project_id),
                            str(engine_kind),
                        ),
                    )
            else:
                self.conn.execute(
                    """
                    UPDATE engine_runtime_state
                    SET runtime_status=?,
                        last_stopped_at=?,
                        last_exit_reason=?,
                        last_error=?,
                        updated_at=?
                    WHERE user_id=? AND project_id=? AND engine_kind=?
                    """,
                    (
                        status,
                        now_ts,
                        reason,
                        (str(error)[:700] if error else None),
                        now_ts,
                        int(user_id),
                        int(project_id),
                        str(engine_kind),
                    ),
                )
            self.commit_safe()

    def list_engines_to_restore(self, engine_kind="group", stale_after_sec=120):
        now_ts = int(time.time())
        cutoff = int(now_ts - max(1, int(stale_after_sec or 120)))
        return self.execute_read_all(
            """
            SELECT user_id, project_id, engine_kind, desired_running, runtime_status, last_heartbeat, run_token, last_error
            FROM engine_runtime_state
            WHERE engine_kind=?
              AND desired_running=1
              AND (
                    runtime_status != 'running'
                    OR COALESCE(last_heartbeat, 0) <= ?
                  )
            ORDER BY updated_at ASC
            """,
            (str(engine_kind), cutoff),
        )

    def get_engine_state(self, user_id, project_id, engine_kind="group"):
        return self.execute_read_one(
            """
            SELECT user_id, project_id, engine_kind, desired_running, runtime_status, last_heartbeat,
                   last_started_at, last_stopped_at, last_exit_reason, last_error, run_token, updated_at
            FROM engine_runtime_state
            WHERE user_id=? AND project_id=? AND engine_kind=?
            """,
            (int(user_id), int(project_id), str(engine_kind)),
        )

    def list_user_engine_states(self, user_id, engine_kind="group"):
        return self.execute_read_all(
            """
            SELECT project_id, desired_running, runtime_status, last_heartbeat, last_started_at,
                   last_stopped_at, last_exit_reason, last_error, run_token
            FROM engine_runtime_state
            WHERE user_id=? AND engine_kind=?
            ORDER BY project_id ASC
            """,
            (int(user_id), str(engine_kind)),
        )

    # --- INVITES ---
    def create_invite(self, owner_id, code, expires_at=None, uses_limit=1):
        self.execute_write(
            """
            INSERT INTO invites (code, created_by, created_at, expires_at, uses_limit, uses_count, revoked, used_by, used_at)
            VALUES (?, ?, ?, ?, ?, 0, 0, NULL, NULL)
            """,
            (code, owner_id, int(time.time()), expires_at, int(uses_limit or 1)),
        )

    def revoke_invite(self, code):
        return self.execute_write("UPDATE invites SET revoked=1 WHERE code=?", (code,))

    def list_invites(self):
        return self.execute_read_all(
            """
            SELECT code, created_by, created_at, expires_at, uses_limit, uses_count, revoked, used_by, used_at
            FROM invites
            ORDER BY created_at DESC
            """
        )

    def consume_invite(self, user_id, code):
        now_ts = int(time.time())
        with self.lock:
            row = self.conn.execute(
                """
                SELECT code, expires_at, uses_limit, uses_count, revoked
                FROM invites WHERE code=?
                """,
                (code,),
            ).fetchone()
            if not row:
                return False, "Код не знайдено"
            _, expires_at, uses_limit, uses_count, revoked = row
            if int(revoked or 0) == 1:
                return False, "Код відкликано"
            if expires_at and int(expires_at) < now_ts:
                return False, "Код протермінований"
            if int(uses_count or 0) >= int(uses_limit or 1):
                return False, "Код вже використано"

            self.conn.execute(
                """
                UPDATE invites
                SET uses_count=uses_count+1, used_by=?, used_at=?
                WHERE code=?
                """,
                (user_id, now_ts, code),
            )
            self.conn.execute(
                """
                UPDATE users
                SET status='active',
                    access_granted_at=COALESCE(access_granted_at, ?),
                    invite_code_used=?,
                    invited_by=COALESCE(invited_by, (SELECT created_by FROM invites WHERE code=?))
                WHERE user_id=?
                """,
                (now_ts, code, code, user_id),
            )
            self.commit_safe()
            return True, "OK"

    # --- OWNERSHIP ---
    def is_folder_owned_by_user(self, user_id, folder_id):
        row = self.execute_read_one(
            "SELECT 1 FROM folders WHERE id=? AND user_id=?",
            (folder_id, user_id),
        )
        return bool(row)

    def is_chat_owned_by_user(self, user_id, chat_id):
        row = self.execute_read_one(
            """
            SELECT 1
            FROM folder_chats fc
            JOIN folders f ON f.id = fc.folder_id
            WHERE fc.id=? AND f.user_id=?
            """,
            (chat_id, user_id),
        )
        return bool(row)

    def is_template_owned_by_user(self, user_id, template_id):
        row = self.execute_read_one(
            "SELECT 1 FROM templates WHERE id=? AND user_id=?",
            (template_id, user_id),
        )
        return bool(row)

    def is_account_owned_by_user(self, user_id, account_id_or_phone):
        if isinstance(account_id_or_phone, int):
            row = self.execute_read_one(
                "SELECT 1 FROM accounts WHERE id=? AND user_id=?",
                (account_id_or_phone, user_id),
            )
        else:
            row = self.execute_read_one(
                "SELECT 1 FROM accounts WHERE phone=? AND user_id=?",
                (str(account_id_or_phone), user_id),
            )
        return bool(row)

    # --- ACCOUNT LOCKS ---
    def get_account_id(self, user_id, phone):
        row = self.execute_read_one(
            "SELECT id FROM accounts WHERE user_id=? AND phone=? LIMIT 1",
            (user_id, phone),
        )
        return int(row[0]) if row else None

    def acquire_account_lock(self, account_id, user_id, lock_token):
        now_ts = int(time.time())
        with self.lock:
            row = self.conn.execute(
                "SELECT locked_by_user_id, lock_token FROM account_locks WHERE account_id=?",
                (account_id,),
            ).fetchone()
            if row:
                locked_by, current_token = int(row[0]), row[1]
                if locked_by == int(user_id) and current_token == lock_token:
                    return True
                # Allow the same owner to reclaim stale lock after process restart.
                if locked_by == int(user_id):
                    self.conn.execute(
                        """
                        UPDATE account_locks
                        SET lock_token=?, acquired_at=?
                        WHERE account_id=? AND locked_by_user_id=?
                        """,
                        (str(lock_token), now_ts, int(account_id), int(user_id)),
                    )
                    self.commit_safe()
                    return True
                return False
            self.conn.execute(
                """
                INSERT INTO account_locks (account_id, locked_by_user_id, lock_token, acquired_at)
                VALUES (?, ?, ?, ?)
                """,
                (int(account_id), int(user_id), str(lock_token), now_ts),
            )
            self.commit_safe()
            return True

    def release_account_lock(self, account_id, user_id, lock_token):
        return self.execute_write(
            """
            DELETE FROM account_locks
            WHERE account_id=? AND locked_by_user_id=? AND lock_token=?
            """,
            (int(account_id), int(user_id), str(lock_token)),
        )

    def get_account_lock(self, account_id):
        return self.execute_read_one(
            "SELECT account_id, locked_by_user_id, lock_token, acquired_at FROM account_locks WHERE account_id=?",
            (int(account_id),),
        )

    def force_release_account_lock(self, account_id=None, phone=None):
        if account_id is not None:
            return self.execute_write(
                "DELETE FROM account_locks WHERE account_id=?",
                (int(account_id),),
            )
        if phone:
            return self.execute_write(
                "DELETE FROM account_locks WHERE account_id IN (SELECT id FROM accounts WHERE phone=?)",
                (str(phone),),
            )
        return 0

    # --- ACCOUNTS ---
    def add_account(self, user_id, phone, session_file, api_id, api_hash, username, name=None, tg_id=None):
        self.cursor.execute(
            """
            INSERT INTO accounts (phone, user_id, session_file, api_id, api_hash, username, name, tg_id, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active')
            ON CONFLICT(user_id, phone) DO UPDATE SET
                session_file=excluded.session_file,
                api_id=excluded.api_id,
                api_hash=excluded.api_hash,
                username=excluded.username,
                name=excluded.name,
                tg_id=excluded.tg_id,
                status='active'
            """,
            (phone, user_id, session_file, api_id, api_hash, username, name, tg_id),
        )
        self.commit_safe()

    def get_all_worker_tg_ids(self):
        rows = self.cursor.execute("SELECT tg_id FROM accounts WHERE tg_id IS NOT NULL").fetchall()
        return [r[0] for r in rows if r and r[0]]

    def get_active_accounts(self, user_id):
        # Повертаємо всі акаунти, щоб показати і забанені теж (для керування)
        return self.cursor.execute(
            "SELECT phone, username, status, next_action_time, name FROM accounts WHERE user_id = ?",
            (user_id,),
        ).fetchall()

    def update_account_status(self, phone, status, reason=None, next_action_time=0, user_id=None):
        if user_id is None:
            self.cursor.execute(
                "UPDATE accounts SET status=?, status_reason=?, next_action_time=? WHERE phone=?",
                (status, reason, next_action_time, phone),
            )
        else:
            self.cursor.execute(
                "UPDATE accounts SET status=?, status_reason=?, next_action_time=? WHERE phone=? AND user_id=?",
                (status, reason, next_action_time, phone, user_id),
            )
        self.commit_safe()

    def migrate_proxies(self):
        """Створює колонки для проксі, якщо їх немає"""
        cols = [
            "proxy_type TEXT DEFAULT 'socks5'",
            "proxy_ip TEXT",
            "proxy_port INTEGER",
            "proxy_user TEXT",
            "proxy_pass TEXT",
        ]
        for col in cols:
            try:
                self.cursor.execute(f"ALTER TABLE accounts ADD COLUMN {col}")
            except Exception:
                pass
        self.commit_safe()

    def set_proxy(self, phone, ip, port, user, password, p_type="socks5", user_id=None):
        if user_id is None:
            self.cursor.execute(
                """
                UPDATE accounts
                SET proxy_ip=?, proxy_port=?, proxy_user=?, proxy_pass=?, proxy_type=?
                WHERE phone=?
                """,
                (ip, port, user, password, p_type, phone),
            )
        else:
            self.cursor.execute(
                """
                UPDATE accounts
                SET proxy_ip=?, proxy_port=?, proxy_user=?, proxy_pass=?, proxy_type=?
                WHERE phone=? AND user_id=?
                """,
                (ip, port, user, password, p_type, phone, user_id),
            )
        self.commit_safe()

    def get_proxy(self, phone, user_id=None):
        """Повертає словник для Pyrogram або None"""
        if user_id is None:
            row = self.cursor.execute(
                "SELECT proxy_type, proxy_ip, proxy_port, proxy_user, proxy_pass FROM accounts WHERE phone=? ORDER BY id ASC LIMIT 1",
                (phone,),
            ).fetchone()
        else:
            row = self.cursor.execute(
                "SELECT proxy_type, proxy_ip, proxy_port, proxy_user, proxy_pass FROM accounts WHERE phone=? AND user_id=? LIMIT 1",
                (phone, user_id),
            ).fetchone()

        if row and row[1] and row[2]:
            import socks  # type: ignore

            scheme = socks.SOCKS5 if row[0] == 'socks5' else socks.HTTP
            return {
                "scheme": scheme,
                "hostname": row[1],
                "port": int(row[2]),
                "username": row[3],
                "password": row[4],
            }
        return None

    def soft_delete_account(self, user_id, phone):
        acc_row = self.cursor.execute(
            "SELECT id FROM accounts WHERE user_id = ? AND phone = ?",
            (user_id, phone),
        ).fetchone()
        self.cursor.execute("DELETE FROM accounts WHERE user_id = ? AND phone = ?", (user_id, phone))
        if acc_row:
            self.cursor.execute("DELETE FROM folder_accounts WHERE account_id = ?", (acc_row[0],))
        self.commit_safe()

    # --- FOLDERS (PROJECTS) ---
    def add_folder(self, user_id, name, p_type="group"):
        self.cursor.execute(
            "INSERT INTO folders (user_id, name, project_type) VALUES (?, ?, ?)",
            (user_id, name, p_type),
        )
        self.commit_safe()
        return self.cursor.lastrowid

    def get_user_folders(self, user_id):
        return self.cursor.execute(
            "SELECT id, name, content_text, content_photo, COALESCE(project_type, 'group') FROM folders WHERE user_id = ?",
            (user_id,),
        ).fetchall()

    def update_folder_content(self, p_id, text=_UNSET, photo=_UNSET, user_id=None):
        if text is not _UNSET:
            if user_id is None:
                self.cursor.execute("UPDATE folders SET content_text = ? WHERE id = ?", (text, p_id))
            else:
                self.cursor.execute("UPDATE folders SET content_text = ? WHERE id = ? AND user_id = ?", (text, p_id, user_id))
        if photo is not _UNSET:
            if user_id is None:
                self.cursor.execute("UPDATE folders SET content_photo = ? WHERE id = ?", (photo, p_id))
            else:
                self.cursor.execute("UPDATE folders SET content_photo = ? WHERE id = ? AND user_id = ?", (photo, p_id, user_id))
        self.commit_safe()

    def get_folder_by_id(self, p_id, user_id=None):
        if user_id is None:
            return self.cursor.execute("SELECT * FROM folders WHERE id=?", (p_id,)).fetchone()
        return self.cursor.execute("SELECT * FROM folders WHERE id=? AND user_id=?", (p_id, user_id)).fetchone()

    def migrate_join_mode(self):
        """Додає налаштування вступу в таблицю папок"""
        try:
            self.cursor.execute("ALTER TABLE folders ADD COLUMN join_mode INTEGER DEFAULT 1")
        except Exception:
            pass
        self.commit_safe()

    def toggle_join_mode(self, p_id, user_id=None):
        """Перемикає режим вступу"""
        if user_id is None:
            current_row = self.cursor.execute(
                "SELECT join_mode FROM folders WHERE id=?",
                (p_id,),
            ).fetchone()
        else:
            current_row = self.cursor.execute(
                "SELECT join_mode FROM folders WHERE id=? AND user_id=?",
                (p_id, user_id),
            ).fetchone()
        current = current_row[0] if current_row else 1
        new_val = 0 if current else 1
        if user_id is None:
            self.cursor.execute("UPDATE folders SET join_mode=? WHERE id=?", (new_val, p_id))
        else:
            self.cursor.execute("UPDATE folders SET join_mode=? WHERE id=? AND user_id=?", (new_val, p_id, user_id))
        self.commit_safe()
        return new_val

    def toggle_dist_mode(self, p_id, user_id=None):
        if user_id is None:
            current = self.cursor.execute("SELECT dist_mode FROM folders WHERE id=?", (p_id,)).fetchone()
        else:
            current = self.cursor.execute("SELECT dist_mode FROM folders WHERE id=? AND user_id=?", (p_id, user_id)).fetchone()
        new_val = 0 if current and current[0] else 1
        if user_id is None:
            self.cursor.execute("UPDATE folders SET dist_mode=? WHERE id=?", (new_val, p_id))
        else:
            self.cursor.execute("UPDATE folders SET dist_mode=? WHERE id=? AND user_id=?", (new_val, p_id, user_id))
        self.commit_safe()
        return new_val

    # --- CHATS ---
    def add_chat_to_folder(self, folder_id, title, link, count, chat_id=None):
        exist = self.cursor.execute(
            "SELECT id FROM folder_chats WHERE folder_id=? AND link=?",
            (folder_id, link),
        ).fetchone()
        if not exist:
            if chat_id is None:
                try:
                    link_s = (link or "").strip()
                    if link_s.lstrip("-").isdigit():
                        chat_id = int(link_s)
                except Exception:
                    chat_id = None
            self.cursor.execute(
                "INSERT INTO folder_chats (folder_id, title, link, participants_count) VALUES (?, ?, ?, ?)",
                (folder_id, title, link, count),
            )
            if chat_id is not None:
                try:
                    self.cursor.execute(
                        "UPDATE folder_chats SET chat_id = ?, tg_id = ? WHERE folder_id = ? AND link = ?",
                        (int(chat_id), int(chat_id), folder_id, link),
                    )
                except Exception:
                    pass
            self.commit_safe()
            return True
        return False

    def add_chats_to_folder_bulk(self, folder_id, links):
        try:
            if not links:
                return 0
            norm = []
            seen = set()
            for l in links:
                s = (l or "").strip()
                if not s:
                    continue
                k = s.lower()
                if k in seen:
                    continue
                seen.add(k)
                norm.append(s)

            if not norm:
                return 0

            placeholders = ",".join(["?"] * len(norm))
            existing = self.cursor.execute(
                f"SELECT link FROM folder_chats WHERE folder_id=? AND link IN ({placeholders})",
                [folder_id] + norm,
            ).fetchall()
            existing_set = set([(r[0] or "").lower() for r in (existing or [])])

            rows = []
            for s in norm:
                if s.lower() in existing_set:
                    continue
                rows.append((folder_id, s, s, 0))

            if not rows:
                return 0

            self.cursor.executemany(
                "INSERT INTO folder_chats (folder_id, title, link, participants_count) VALUES (?, ?, ?, ?)",
                rows,
            )
            self.commit_safe()
            return len(rows)
        except Exception:
            try:
                self.commit_safe()
            except Exception:
                pass
            return 0

    def get_chats_page(self, folder_id, page, per_page=10, user_id=None):
        offset = (page - 1) * per_page
        if user_id is None:
            return self.cursor.execute(
                "SELECT id, title, link, is_special FROM folder_chats WHERE folder_id = ? LIMIT ? OFFSET ?",
                (folder_id, per_page, offset),
            ).fetchall()
        return self.cursor.execute(
            """
            SELECT fc.id, fc.title, fc.link, fc.is_special
            FROM folder_chats fc
            JOIN folders f ON f.id = fc.folder_id
            WHERE fc.folder_id = ? AND f.user_id = ?
            LIMIT ? OFFSET ?
            """,
            (folder_id, user_id, per_page, offset),
        ).fetchall()

    def count_chats(self, folder_id, user_id=None):
        if user_id is None:
            return self.cursor.execute(
                "SELECT COUNT(*) FROM folder_chats WHERE folder_id = ?",
                (folder_id,),
            ).fetchone()[0]
        row = self.cursor.execute(
            """
            SELECT COUNT(*)
            FROM folder_chats fc
            JOIN folders f ON f.id = fc.folder_id
            WHERE fc.folder_id = ? AND f.user_id = ?
            """,
            (folder_id, user_id),
        ).fetchone()
        return row[0] if row else 0

    def get_chat_by_id(self, c_id, user_id=None):
        if user_id is None:
            return self.cursor.execute("SELECT * FROM folder_chats WHERE id=?", (c_id,)).fetchone()
        return self.cursor.execute(
            """
            SELECT fc.*
            FROM folder_chats fc
            JOIN folders f ON f.id = fc.folder_id
            WHERE fc.id=? AND f.user_id=?
            """,
            (c_id, user_id),
        ).fetchone()

    def set_special_mode(self, c_id, msg_id, timer):
        self.cursor.execute(
            "UPDATE folder_chats SET is_special=1, special_message_id=?, special_timer_seconds=? WHERE id=?",
            (msg_id, timer, c_id),
        )
        self.commit_safe()

    def reset_to_general(self, c_id):
        self.cursor.execute("UPDATE folder_chats SET is_special=0 WHERE id=?", (c_id,))
        self.commit_safe()

    # --- BINDING ---
    def bind_account_to_folder(self, folder_id, phone, user_id=None):
        if user_id is None:
            owner = self.cursor.execute("SELECT user_id FROM folders WHERE id=?", (folder_id,)).fetchone()
            user_id = owner[0] if owner else None
        if user_id is None:
            return
        acc = self.cursor.execute(
            "SELECT id, phone FROM accounts WHERE user_id=? AND phone=? LIMIT 1",
            (user_id, phone),
        ).fetchone()
        if not acc:
            return
        self.cursor.execute(
            "INSERT OR IGNORE INTO folder_accounts (folder_id, account_id, account_phone) VALUES (?, ?, ?)",
            (folder_id, int(acc[0]), acc[1]),
        )
        self.commit_safe()

    def unbind_account_from_folder(self, folder_id, phone, user_id=None):
        if user_id is None:
            owner = self.cursor.execute("SELECT user_id FROM folders WHERE id=?", (folder_id,)).fetchone()
            user_id = owner[0] if owner else None
        if user_id is None:
            return
        acc = self.cursor.execute(
            "SELECT id FROM accounts WHERE user_id=? AND phone=? LIMIT 1",
            (user_id, phone),
        ).fetchone()
        if acc:
            self.cursor.execute(
                "DELETE FROM folder_accounts WHERE folder_id = ? AND account_id = ?",
                (folder_id, int(acc[0])),
            )
        self.commit_safe()

    def get_folder_accounts(self, folder_id):
        return self.get_folder_accounts_filtered(folder_id)

    def get_folder_accounts_filtered(self, folder_id, only_core=False):
        role_clause = " AND a.role = 'core'" if only_core else ""
        return self.cursor.execute(
            f"""
            SELECT a.phone FROM accounts a
            JOIN folder_accounts fa ON a.id = fa.account_id
            WHERE fa.folder_id = ? AND a.status != 'dead'{role_clause}
            """,
            (folder_id,),
        ).fetchall()

    # --- TEMPLATES ---
    def add_template(self, user_id, name, text, photo):
        self.cursor.execute(
            "INSERT INTO templates (user_id, name, content_text, content_photo) VALUES (?, ?, ?, ?)",
            (user_id, name, text, photo),
        )
        self.commit_safe()

    def get_user_templates(self, user_id):
        return self.cursor.execute(
            "SELECT id, name FROM templates WHERE user_id = ?",
            (user_id,),
        ).fetchall()

    def get_template(self, t_id, user_id=None):
        if user_id is None:
            return self.cursor.execute(
                "SELECT * FROM templates WHERE id = ?",
                (t_id,),
            ).fetchone()
        return self.cursor.execute(
            "SELECT * FROM templates WHERE id = ? AND user_id = ?",
            (t_id, user_id),
        ).fetchone()

    def delete_template(self, t_id, user_id=None):
        if user_id is None:
            self.cursor.execute("DELETE FROM templates WHERE id = ?", (t_id,))
        else:
            self.cursor.execute("DELETE FROM templates WHERE id = ? AND user_id = ?", (t_id, user_id))
        self.commit_safe()

from __future__ import annotations

import os
import re
import shutil
import random
import asyncio
import time
import datetime
import io
import math
import base64
import qrcode
import socket
import sys
import urllib.request
import urllib.error
from urllib.parse import parse_qs, urlparse

# Allow running this file directly (python Telegram_Manager/modules/admin_bot.py)
# by ensuring Telegram_Manager root is on sys.path.
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_TG_MANAGER_ROOT = os.path.dirname(_THIS_DIR)
if _TG_MANAGER_ROOT not in sys.path:
    sys.path.insert(0, _TG_MANAGER_ROOT)

import socks  # type: ignore
try:
    from PIL import Image, PngImagePlugin
except Exception:
    Image = None
    PngImagePlugin = None

from pyrogram import Client, filters
from pyrogram import enums
from modules.pm_tools.parser_ui import pm_parser_kb
from modules.pm_tools.scraper_engine import run_nft_scraper
from modules.pm_tools.pm_engine import run_pm_engine
from pyrogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)
from pyrogram.errors import (
    AuthRestart,
    FloodWait,
    InviteRequestSent,
    AuthKeyUnregistered,
    InviteHashExpired,
    PhoneCodeExpired,
    PhoneCodeInvalid,
    PhoneNumberInvalid,
    PasswordHashInvalid,
    RPCError,
    SessionPasswordNeeded,
    SessionRevoked,
    UserDeactivated,
    UserAlreadyParticipant,
    UsernameInvalid,
    UsernameNotOccupied,
    MessageNotModified,
    ChatWriteForbidden,
    ChatAdminRequired,
    ChatRestricted,
)

try:
    from pyrogram.errors import UserBannedInChannel, ChannelPrivate
except Exception:
    UserBannedInChannel = Exception
    ChannelPrivate = Exception

try:
    from pyrogram.errors import Forbidden
except Exception:
    from pyrogram.errors import ChatWriteForbidden as Forbidden

from pyrogram.raw import functions, types as raw_types
from pyrogram.raw.functions.auth import ExportLoginToken
from pyrogram.raw.functions.chatlists import CheckChatlistInvite

# --- ІМПОРТИ ДЛЯ STEALTH (ВИПРАВЛЕНІ) ---
from pyrogram.raw.functions.account import SetPrivacy
from pyrogram.raw.types import (
    InputPrivacyKeyStatusTimestamp,
    InputPrivacyKeyPhoneNumber,
    InputPrivacyKeyProfilePhoto,
    InputPrivacyKeyForwards,
    InputPrivacyValueDisallowAll,
)
from pyrogram.raw.types.auth import LoginTokenSuccess, LoginToken
from pyrogram.raw.types.chatlists import ChatlistInvite


from core.config import (
    API_ID,
    API_HASH,
    BOT_TOKEN,
    ADMIN_IDS,
    OWNER_IDS,
    DB_NAME,
    SESSIONS_DIR,
    LOG_CHANNEL_ID,
    LOG_CHANNEL_INVITE,
    INVITE_REQUIRED,
    LOCK_ENABLED,
    LOCK_STRICT,
    USER_DATA_ROOT,
    SCHEDULER_SMALL_CHAT_THRESHOLD,
    SCHEDULER_SMALL_MIN_INTERVAL_MIN,
    SCHEDULER_SMALL_MAX_INTERVAL_MIN,
    SCHEDULER_LARGE_MIN_INTERVAL_MIN,
    SCHEDULER_LARGE_MAX_INTERVAL_MIN,
    SCHEDULER_SKIP_BACKOFF_MIN_HOURS,
    SCHEDULER_SKIP_BACKOFF_MAX_HOURS,
    SCHEDULER_IDLE_SLEEP_MIN_SEC,
    SCHEDULER_IDLE_SLEEP_MAX_SEC,
    WORKER_HOURLY_CAP_MIN,
    WORKER_HOURLY_CAP_MAX,
    WORKER_DAILY_CAP,
    WORKER_RISK_WINDOW_SEC,
    WORKER_RISK_THRESHOLD,
    WORKER_RISK_COOLDOWN_MIN_SEC,
    WORKER_RISK_COOLDOWN_MAX_SEC,
    MAX_ACTIVE_WORKERS,
    ENGINE_RESTORE_ENABLED,
    ENGINE_RESTORE_STAGGER_MIN_SEC,
    ENGINE_RESTORE_STAGGER_MAX_SEC,
    ENGINE_HEARTBEAT_SEC,
    PM_RELAY_TO_LOG_CHANNEL,
    PM_RELAY_FALLBACK_DM,
    WELCOME_SOLVER_ENABLED,
    WELCOME_SCAN_LIMIT,
    WELCOME_SCAN_TIMEOUT_SEC,
    WELCOME_RETRY_INTERVAL_SEC,
    WELCOME_MAX_CLICK_ATTEMPTS,
    WELCOME_ALLOW_SEND_IF_UNVERIFIED,
)
from core.database import Database

# --- SMART CAPTCHA MODULE ---

def solve_simple_math(text):
    """Шукає вирази типу '2 + 5' або '10 minus 3' і повертає результат."""
    try:
        text = (text or "").lower().replace("x", "*").replace("х", "*")

        match = re.search(r"(\d+)\s*([\+\-\*\/]|plus|minus|add)\s*(\d+)", text)
        if match:
            a, op, b = match.groups()
            a, b = int(a), int(b)
            if op in ["+", "plus", "add"]:
                return str(a + b)
            if op in ["-", "minus"]:
                return str(a - b)
            if op in ["*", "x"]:
                return str(a * b)
    except Exception:
        pass
    return None


def solve_text_question(text):
    """Розпізнає текстові питання, які не є чистою математикою."""
    text = (text or "").lower()

    qa_map = {
        "столиця україни": "Київ",
        "столица украины": "Киев",
        "capital of ukraine": "Kyiv",
        "колір неба": "синій",
        "цвет неба": "синий",
        "якого кольору трава": "зелена",
        "напишіть 'так'": "так",
        "напишите 'да'": "да",
    }

    for question, answer in qa_map.items():
        if question in text:
            return answer
    return None


def sanitize_outgoing_text(s: str) -> str:
    if not s:
        return ""
    s = str(s)
    s = "".join(ch for ch in s if (ch == "\n" or ch == "\t" or ord(ch) >= 32))

    stripped = s.strip()
    invisible = ["\u200b", "\u200c", "\u200d", "\ufeff"]
    visible_check = stripped
    for c in invisible:
        visible_check = visible_check.replace(c, "")
    if not visible_check.strip():
        return ""
    return stripped


def _split_spintax_options(chunk: str) -> list[str]:
    options = []
    cur = []
    depth = 0
    for ch in chunk:
        if ch == "{" :
            depth += 1
            cur.append(ch)
            continue
        if ch == "}":
            depth = max(0, depth - 1)
            cur.append(ch)
            continue
        if ch == "|" and depth == 0:
            options.append("".join(cur))
            cur = []
            continue
        cur.append(ch)
    options.append("".join(cur))
    return options


def parse_spintax(text: str | None, max_depth: int = 20):
    if text is None or text == "":
        return text
    if not isinstance(text, str):
        try:
            text = str(text)
        except Exception:
            return text
    if "{" not in text:
        return text

    def _expand_once(src: str) -> tuple[str, bool]:
        start = src.find("{")
        if start < 0:
            return src, False
        depth = 0
        end = -1
        for i in range(start, len(src)):
            ch = src[i]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = i
                    break
        if end < 0:
            return src, False

        inside = src[start + 1 : end]
        parts = _split_spintax_options(inside)
        if not parts:
            return src, False
        pick = random.choice(parts)
        out = src[:start] + pick + src[end + 1 :]
        return out, True

    try:
        result = str(text)
        for _ in range(max(1, int(max_depth))):
            result, changed = _expand_once(result)
            if not changed:
                break
        return result
    except Exception:
        return text


def _mutate_image_bytes(raw_bytes: bytes, name_hint: str = "photo.jpg", force_jpeg: bool = False):
    if Image is None:
        return None

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img.load()
            if img.mode in ("P", "L"):
                img = img.convert("RGB")

            w, h = img.size
            if w <= 0 or h <= 0:
                return None

            px = img.load()
            for _ in range(2):
                x = random.randint(0, w - 1)
                y = random.randint(0, h - 1)
                cur = px[x, y]
                if isinstance(cur, tuple):
                    arr = list(cur)
                    if arr:
                        idx = 0 if len(arr) == 1 else random.randint(0, min(2, len(arr) - 1))
                        arr[idx] = max(0, min(255, int(arr[idx]) + random.choice([-1, 1])))
                        px[x, y] = tuple(arr)
                else:
                    px[x, y] = max(0, min(255, int(cur) + random.choice([-1, 1])))

            out = io.BytesIO()
            img_format = (getattr(img, "format", None) or "").upper()
            if not force_jpeg and img_format == "PNG":
                save_kwargs = {"compress_level": random.randint(1, 6)}
                if PngImagePlugin is not None:
                    pnginfo = PngImagePlugin.PngInfo()
                    pnginfo.add_text("nonce", os.urandom(6).hex())
                    save_kwargs["pnginfo"] = pnginfo
                img.save(out, format="PNG", **save_kwargs)
                ext = "png"
            else:
                if img.mode in ("RGBA", "LA"):
                    img = img.convert("RGB")
                img.save(
                    out,
                    format="JPEG",
                    quality=random.randint(88, 95),
                    optimize=False,
                    progressive=random.choice([True, False]),
                )
                ext = "jpg"

            out.seek(0)
            out.name = f"u_{int(time.time()*1000)}_{random.randint(1000,9999)}.{ext}"
            return out
    except Exception:
        return None


def randomize_photo_hash(photo_path: str):
    if not photo_path or not isinstance(photo_path, str):
        return photo_path
    if Image is None:
        return photo_path
    if not os.path.isfile(photo_path):
        return photo_path
    try:
        with open(photo_path, "rb") as fh:
            raw = fh.read()
        if not raw:
            return photo_path
        mutated = _mutate_image_bytes(raw, name_hint=os.path.basename(photo_path), force_jpeg=True)
        if mutated is None:
            return photo_path
        mutated.name = "image.jpg"
        return mutated
    except Exception:
        return photo_path


async def prepare_unique_photo_payload(worker: Client, photo_source):
    if not photo_source or Image is None:
        return photo_source

    raw = None
    name_hint = "photo.jpg"
    try:
        if isinstance(photo_source, str) and os.path.isfile(photo_source):
            return randomize_photo_hash(photo_source)
        else:
            media = await worker.download_media(photo_source, in_memory=True)
            if hasattr(media, "getvalue"):
                raw = media.getvalue()
                name_hint = getattr(media, "name", name_hint) or name_hint
            elif isinstance(media, (bytes, bytearray)):
                raw = bytes(media)
            elif isinstance(media, str) and os.path.isfile(media):
                with open(media, "rb") as fh:
                    raw = fh.read()
                name_hint = os.path.basename(media)
    except Exception:
        return photo_source

    if not raw:
        return photo_source

    mutated = _mutate_image_bytes(raw, name_hint=name_hint)
    return mutated or photo_source


def mix_homoglyphs(text: str, probability: float = 0.3) -> str:
    return safe_mix_homoglyphs(text, probability=probability)


def safe_mix_homoglyphs(text: str, probability: float = 0.3) -> str:
    if not text:
        return ""

    glyphs = {
        "а": "a",
        "А": "A",
        "е": "e",
        "Е": "E",
        "о": "o",
        "О": "O",
        "р": "p",
        "Р": "P",
        "с": "c",
        "С": "C",
        "х": "x",
        "Х": "X",
        "у": "y",
        "і": "i",
        "М": "M",
        "К": "K",
        "Н": "H",
        "Т": "T",
        "В": "B",
        "a": "а",
        "A": "А",
        "e": "е",
        "E": "Е",
        "o": "о",
        "O": "О",
        "p": "р",
        "P": "Р",
        "c": "с",
        "C": "С",
        "x": "х",
        "X": "Х",
        "y": "у",
        "i": "і",
    }

    protected_pattern = r"(@[A-Za-z0-9_]+|https?://\S+|<[^>]+>)"
    parts = re.split(protected_pattern, str(text))

    result_parts = []
    for part in parts:
        if not part:
            continue

        if re.fullmatch(protected_pattern, part):
            result_parts.append(part)
            continue

        chars = list(part)
        for i in range(len(chars)):
            char = chars[i]
            if char in glyphs and random.random() < probability:
                chars[i] = glyphs[char]

        mixed = "".join(chars)

        invisible_chars = ["\u200b", "\u200c", "\u200d", "\ufeff"]
        if mixed.strip() and random.random() < 0.4:
            insert_at = random.randint(0, len(mixed))
            mixed = mixed[:insert_at] + random.choice(invisible_chars) + mixed[insert_at:]

        result_parts.append(mixed)

    return "".join(result_parts)


def parse_proxy_string(text: str):
    """
    Розпізнає формати:
    1. ip:port:user:pass
    2. user:pass@ip:port
    3. ip:port (без пароля)
    """
    raw = (text or "").strip()

    proxy_type = "socks5"
    low = raw.lower()
    if low.startswith("http://") or low.startswith("https://"):
        proxy_type = "http"
    elif low.startswith("socks5://") or low.startswith("socks://"):
        proxy_type = "socks5"

    text = raw.replace("http://", "").replace("https://", "").replace("socks5://", "").replace("socks://", "")

    ip, port, user, password = None, None, None, None

    try:
        if "@" in text:
            auth, addr = text.split("@")
            user, password = auth.split(":")
            ip, port = addr.split(":")
        elif text.count(":") == 3:
            ip, port, user, password = text.split(":")
        elif text.count(":") == 1:
            ip, port = text.split(":")
        else:
            return None

        return {
            "ip": ip,
            "port": int(port),
            "user": user,
            "pass": password,
            "type": proxy_type,
        }
    except Exception:
        return None


def format_pyrogram_proxy(db_proxy_dict):
    if not db_proxy_dict:
        return None

    raw_type = db_proxy_dict.get("type") or db_proxy_dict.get("scheme") or "socks5"
    scheme = "http" if "http" in str(raw_type).lower() else "socks5"

    hostname = db_proxy_dict.get("ip") or db_proxy_dict.get("hostname")
    port = db_proxy_dict.get("port")
    if not hostname or not port:
        return None

    return {
        "scheme": scheme,
        "hostname": hostname,
        "port": int(port),
        "username": db_proxy_dict.get("user") or db_proxy_dict.get("username") or None,
        "password": db_proxy_dict.get("pass") or db_proxy_dict.get("password") or None,
    }


def check_proxy_live(proxy_data):
    """
    Бронебійна перевірка проксі через PySocks (саме її використовує Pyrogram).
    Працює і для HTTP, і для SOCKS5.
    """
    p_type = str(proxy_data.get("type", "socks5") or "socks5").lower()
    ip = proxy_data.get("ip")
    port = int(proxy_data.get("port"))
    user = proxy_data.get("user")
    pwd = proxy_data.get("pass")

    # Telegram DC IPs (any success is enough to prove proxy works for workers)
    targets = [
        ("149.154.167.50", 443),
        ("149.154.167.51", 443),
        ("149.154.167.91", 443),
        ("91.108.56.130", 443),
    ]

    preferred = socks.HTTP if p_type in ("http", "https") else socks.SOCKS5
    protocols_to_try = [preferred] + ([socks.SOCKS5] if preferred == socks.HTTP else [socks.HTTP])

    last_err = "Unknown error"
    for proto in protocols_to_try:
        for host, dst_port in targets:
            try:
                s = socks.socksocket()
                s.set_proxy(proto, ip, port, True, user, pwd)
                s.settimeout(10)
                s.connect((host, dst_port))
                s.close()
                return True, ip
            except Exception as e:
                last_err = str(e)
                try:
                    s.close()
                except Exception:
                    pass

    return False, last_err


def test_proxy_connection(proxy_data):
    return check_proxy_live(proxy_data)


WELCOME_TEXT_MARKERS = (
    "verify",
    "human",
    "captcha",
    "click",
    "click button",
    "i am not a bot",
    "shieldy",
    "rose",
    "натисніть",
    "підтверд",
    "не робот",
    "перевір",
    "вериф",
)

WELCOME_BUTTON_MARKERS = (
    "verify",
    "i am human",
    "human",
    "agree",
    "continue",
    "done",
    "ready",
    "я людина",
    "підтверд",
    "продовжити",
    "далі",
    "готово",
    "✅",
)


def _welcome_result(
    *,
    detected: bool = False,
    clicked: bool = False,
    method: str | None = None,
    reason: str = "not_found",
    details: str | None = None,
) -> dict:
    return {
        "detected": bool(detected),
        "clicked": bool(clicked),
        "method": method,
        "reason": str(reason),
        "details": details,
    }


def _message_text_blob(msg) -> str:
    text = getattr(msg, "text", None) or ""
    caption = getattr(msg, "caption", None) or ""
    if text and caption:
        return f"{text}\n{caption}"
    return text or caption


def _extract_start_from_button_url(url: str):
    try:
        parsed = urlparse(str(url or "").strip())
        if parsed.scheme in ("http", "https") and parsed.netloc.lower() in ("t.me", "telegram.me", "www.t.me"):
            domain = (parsed.path or "").strip("/").split("/")[0].strip()
            if not domain or domain.startswith("+"):
                return None
            qs = parse_qs(parsed.query or "")
            payload = (qs.get("start", [""])[0] or "").strip()
            return domain, payload
        if parsed.scheme == "tg" and parsed.netloc.lower() == "resolve":
            qs = parse_qs(parsed.query or "")
            domain = (qs.get("domain", [""])[0] or "").strip()
            payload = (qs.get("start", [""])[0] or "").strip()
            if domain:
                return domain, payload
    except Exception:
        return None
    return None


def _extract_our_join_message_ids(history, my_id: int) -> set:
    join_ids = set()
    for msg in history:
        try:
            members = getattr(msg, "new_chat_members", None) or []
            for member in members:
                if int(getattr(member, "id", 0) or 0) == int(my_id):
                    join_ids.add(int(getattr(msg, "id", 0) or 0))
                    break
        except Exception:
            continue
    return join_ids


def _get_candidate_buttons(msg):
    out = []
    markup = getattr(msg, "reply_markup", None)
    if not markup or not hasattr(markup, "inline_keyboard"):
        return out
    for row in markup.inline_keyboard:
        for btn in row:
            btn_text = (getattr(btn, "text", None) or "").strip()
            btn_text_l = btn_text.lower()
            is_verify = any(w in btn_text_l for w in WELCOME_BUTTON_MARKERS)
            callback_data = getattr(btn, "callback_data", None)
            btn_url = getattr(btn, "url", None)
            if callback_data:
                out.append(
                    {
                        "kind": "callback",
                        "priority": 0 if is_verify else 1,
                        "text": btn_text,
                        "callback_data": callback_data,
                        "url": None,
                        "is_verify": is_verify,
                    }
                )
                continue
            if btn_url:
                parsed = _extract_start_from_button_url(btn_url)
                if parsed:
                    bot_username, payload = parsed
                    out.append(
                        {
                            "kind": "url_start",
                            "priority": 2 if is_verify else 3,
                            "text": btn_text,
                            "callback_data": None,
                            "url": btn_url,
                            "bot_username": bot_username,
                            "payload": payload,
                            "is_verify": is_verify,
                        }
                    )
    out.sort(key=lambda x: int(x["priority"]))
    return out


def _is_targeted_for_worker(msg_text_l: str, msg, my_tokens: set, my_mention: str | None, join_msg_ids: set):
    targeted = any(token and token in msg_text_l for token in my_tokens)
    try:
        reply_to = int(getattr(msg, "reply_to_message_id", 0) or 0)
        if reply_to and reply_to in join_msg_ids:
            targeted = True
    except Exception:
        pass

    mentions = set(re.findall(r"@[a-z0-9_]{4,32}", msg_text_l))
    explicit_other_user = bool(mentions and my_mention and my_mention not in mentions)
    return targeted, explicit_other_user


async def smart_captcha_solver(worker, chat_id, my_user_info, clicked_cache=None):
    if not WELCOME_SOLVER_ENABLED:
        return _welcome_result(reason="disabled")

    if clicked_cache is None:
        clicked_cache = set()

    my_id = int(getattr(my_user_info, "id", 0) or 0)
    my_username = (getattr(my_user_info, "username", None) or "").strip().lower()
    my_first = (getattr(my_user_info, "first_name", None) or "").strip().lower()
    my_last = (getattr(my_user_info, "last_name", None) or "").strip().lower()
    my_full_name = " ".join([x for x in [my_first, my_last] if x]).strip()
    my_tokens = {str(my_id)}
    if my_first:
        my_tokens.add(my_first)
    if my_full_name:
        my_tokens.add(my_full_name)
    if my_username:
        my_tokens.add(f"@{my_username}")
    my_mention = f"@{my_username}" if my_username else None

    scan_limit = max(5, int(WELCOME_SCAN_LIMIT))
    scan_timeout = max(10, int(WELCOME_SCAN_TIMEOUT_SEC))
    retry_interval = max(1, int(WELCOME_RETRY_INTERVAL_SEC))
    max_click_attempts = max(1, int(WELCOME_MAX_CLICK_ATTEMPTS))
    deadline = time.time() + scan_timeout

    result = _welcome_result(reason="not_found", details=f"scan_limit={scan_limit}")
    saw_welcome = False
    saw_not_targeted = False
    last_click_error = ""
    await asyncio.sleep(random.uniform(2, 5))

    async def _click_callback(message_id, callback_data):
        try:
            await worker.request_callback_answer(chat_id, message_id, callback_data, timeout=5)
        except TypeError:
            await worker.request_callback_answer(chat_id, message_id, callback_data)

    while time.time() < deadline:
        history = []
        try:
            async for msg in worker.get_chat_history(chat_id, limit=scan_limit):
                history.append(msg)
        except Exception as e:
            result["reason"] = "timeout"
            result["details"] = f"history_error: {str(e)[:160]}"
            await asyncio.sleep(retry_interval)
            continue

        if not history:
            await asyncio.sleep(retry_interval)
            continue

        join_msg_ids = _extract_our_join_message_ids(history, my_id)

        for msg in history:
            msg_text = _message_text_blob(msg)
            msg_text_l = msg_text.lower()
            buttons = _get_candidate_buttons(msg)
            has_welcome_text = any(w in msg_text_l for w in WELCOME_TEXT_MARKERS)
            has_welcome_button = any(bool(b.get("is_verify")) for b in buttons)
            if not (has_welcome_text or has_welcome_button):
                continue

            saw_welcome = True
            targeted, explicit_other_user = _is_targeted_for_worker(msg_text_l, msg, my_tokens, my_mention, join_msg_ids)
            if not targeted:
                if explicit_other_user:
                    saw_not_targeted = True
                continue

            result["detected"] = True
            result["reason"] = "click_failed"
            result["details"] = "targeted_welcome_detected"

            math_res = solve_simple_math(msg_text)
            if math_res:
                try:
                    await worker.send_message(chat_id, math_res)
                    return _welcome_result(detected=True, clicked=True, method="math", reason="ok", details=f"message_id={msg.id}")
                except FloodWait as fw:
                    return _welcome_result(detected=True, clicked=False, method="math", reason="click_failed", details=f"floodwait={getattr(fw, 'value', '?')}")
                except Exception as e:
                    last_click_error = str(e)[:180]

            text_res = solve_text_question(msg_text)
            if text_res:
                try:
                    await worker.send_message(chat_id, text_res)
                    return _welcome_result(detected=True, clicked=True, method="text", reason="ok", details=f"message_id={msg.id}")
                except FloodWait as fw:
                    return _welcome_result(detected=True, clicked=False, method="text", reason="click_failed", details=f"floodwait={getattr(fw, 'value', '?')}")
                except Exception as e:
                    last_click_error = str(e)[:180]

            for btn in buttons:
                btn_sig = (
                    int(getattr(msg, "id", 0) or 0),
                    str(btn.get("kind") or ""),
                    str(btn.get("text") or ""),
                    str(btn.get("callback_data") or ""),
                    str(btn.get("url") or ""),
                )
                if btn_sig in clicked_cache:
                    continue
                clicked_cache.add(btn_sig)

                for attempt in range(max_click_attempts):
                    try:
                        if btn.get("kind") == "callback" and btn.get("callback_data"):
                            await _click_callback(msg.id, btn.get("callback_data"))
                            return _welcome_result(
                                detected=True,
                                clicked=True,
                                method="callback",
                                reason="ok",
                                details=f"message_id={msg.id}",
                            )
                        if btn.get("kind") == "url_start":
                            bot_username = str(btn.get("bot_username") or "").strip()
                            payload = str(btn.get("payload") or "").strip()
                            if not bot_username:
                                break
                            cmd = "/start"
                            if payload:
                                cmd += f" {payload}"
                            await worker.send_message(bot_username, cmd)
                            return _welcome_result(
                                detected=True,
                                clicked=True,
                                method="url_start",
                                reason="ok",
                                details=f"bot={bot_username}",
                            )
                    except FloodWait as fw:
                        return _welcome_result(
                            detected=True,
                            clicked=False,
                            method=str(btn.get("kind") or "callback"),
                            reason="click_failed",
                            details=f"floodwait={getattr(fw, 'value', '?')}",
                        )
                    except Exception as e:
                        last_click_error = str(e)[:180]
                        if attempt + 1 < max_click_attempts:
                            await asyncio.sleep(retry_interval)
                        continue

        await asyncio.sleep(retry_interval)

    if result.get("detected"):
        details = result.get("details") or ""
        if last_click_error:
            details = (details + f" | last_error={last_click_error}").strip(" |")
        return _welcome_result(
            detected=True,
            clicked=False,
            method=None,
            reason="click_failed",
            details=details or "targeted_welcome_detected",
        )

    if saw_not_targeted:
        return _welcome_result(detected=False, clicked=False, method=None, reason="not_targeted", details="welcome_for_other_user")
    if saw_welcome:
        return _welcome_result(detected=False, clicked=False, method=None, reason="timeout", details=f"waited={scan_timeout}s")
    return _welcome_result(detected=False, clicked=False, method=None, reason="not_found", details=f"waited={scan_timeout}s")

# --- CONFIG ---
TDESKTOP_API_ID = API_ID
TDESKTOP_API_HASH = API_HASH
DEVICE_MODEL = "MacBook Pro"
SYSTEM_VERSION = "macOS 15.0"
APP_VERSION = "1.0.0"

# --- DEVICE CONFIGURATION ---

DEVICE_MODELS = [
    {"model": "Samsung Galaxy S23 Ultra", "system": "Android 13", "app": "10.1.1"},
    {"model": "Samsung Galaxy A54", "system": "Android 13", "app": "10.0.5"},
    {"model": "Xiaomi Redmi Note 12", "system": "Android 12", "app": "9.6.7"},
    {"model": "Google Pixel 7 Pro", "system": "Android 14", "app": "10.2.3"},
    {"model": "OnePlus 11", "system": "Android 13", "app": "9.7.0"},
    {"model": "iPhone 15 Pro", "system": "iOS 17.0.3", "app": "10.1"},
    {"model": "iPhone 14", "system": "iOS 16.6", "app": "10.0"},
    {"model": "iPhone 13 Mini", "system": "iOS 15.7", "app": "9.6.4"},
    {"model": "iPhone 11", "system": "iOS 16.1", "app": "9.5"},
    {"model": "iPad Pro (12.9-inch)", "system": "iPadOS 17.1", "app": "10.1"},
    {"model": "PC 64bit", "system": "Windows 11", "app": "4.10.2"},
    {"model": "PC 64bit", "system": "Windows 10", "app": "4.9 & 9"},
    {"model": "MacBook Pro", "system": "macOS 14.0", "app": "4.11"},
]


def get_device_config(phone: str):
    """
    Повертає 'постійний' прист-ій для конкретного номера.
    Використовує хеш номера, щоб пристрій не змінювався при перезапуску.
    """
    if not phone:
        return random.choice(DEVICE_MODELS)

    seed_val = sum(ord(c) for c in str(phone))
    idx = seed_val % len(DEVICE_MODELS)
    return DEVICE_MODELS[idx]

LINK_REGEX = r"(?:https?://)?(?:www\.)?(?:t\.me/|telegram\.me/)(?:joinchat/|addlist/)?([a-zA-Z0-9_/+]{3,})|(@[a-zA-Z0-9_]{3,})"


def normalize_import_group_link(raw: str) -> str:
    s = (raw or "").replace("\u200b", "").strip()
    if not s:
        return ""

    s = re.sub(r"^\s*(?:[-*•]+\s*|\d+[.)]\s*)", "", s).strip()
    s = s.split("?")[0].split("#")[0].strip()
    if not s:
        return ""

    m = re.match(r"^(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me)/(.*)$", s, flags=re.IGNORECASE)
    if m:
        path = (m.group(1) or "").strip().strip("/")
        if not path:
            return ""
        path = path.split("?")[0].split("#")[0].strip()
        if not path:
            return ""
        if path.startswith(("+", "joinchat/", "addlist/")):
            return f"https://t.me/{path}"
        if "/" in path:
            path = path.split("/")[0].strip()
        if not path:
            return ""
        if path.lstrip("-").isdigit():
            return path
        return "@" + path.lstrip("@")

    if s.startswith("@"):
        name = s[1:].strip()
        return f"@{name}" if name else ""

    if s.startswith("+"):
        token = s[1:].strip()
        return f"https://t.me/+{token}" if token else ""

    if s.lstrip("-").isdigit():
        return s

    if re.fullmatch(r"[A-Za-z0-9_]{3,}", s):
        return f"@{s}"

    return ""


def extract_group_links_from_text(content: str) -> list[str]:
    links: list[str] = []
    seen: set[str] = set()

    for raw_line in (content or "").splitlines():
        line = (raw_line or "").strip()
        if not line:
            continue

        found_on_line = False
        try:
            matches = list(re.finditer(LINK_REGEX, line))
        except Exception:
            matches = []

        for mm in matches:
            found_on_line = True
            candidate = (mm.group(0) or "").strip()
            norm = normalize_import_group_link(candidate)
            if not norm:
                continue
            key = norm.lower()
            if key in seen:
                continue
            seen.add(key)
            links.append(norm)

        if found_on_line:
            continue

        norm_line = normalize_import_group_link(line)
        if not norm_line:
            continue
        key = norm_line.lower()
        if key in seen:
            continue
        seen.add(key)
        links.append(norm_line)

    return links


def derive_chat_title_from_link(link: str) -> str:
    s = (link or "").strip()
    if not s:
        return "unknown"
    if s.startswith("@"):
        return s[1:] or s
    if s.startswith("https://t.me/"):
        tail = s.replace("https://t.me/", "", 1).strip("/")
        if "/" in tail:
            tail = tail.split("/")[-1].strip() or tail.split("/")[0].strip()
        return tail or s
    return s

admin_app = Client("admin_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)
db = Database(DB_NAME)
auth_states = {}

session_locks = {}

log_channel_state = {
    "checked": False,
    "ready": False,
    "target": None,
    "resolved_target": None,
    "last_check_ts": 0,
}


def get_log_target():
    return log_channel_state.get("resolved_target") or LOG_CHANNEL_ID


def is_admin(user_id: int) -> bool:
    return int(user_id) in ADMIN_IDS


def is_owner(user_id: int) -> bool:
    return int(user_id) in OWNER_IDS


def ensure_dir(path: str):
    try:
        os.makedirs(path, exist_ok=True)
    except Exception:
        pass


def user_base_dir(user_id: int) -> str:
    return os.path.join(USER_DATA_ROOT, str(int(user_id)))


def get_user_sessions_dir(user_id: int) -> str:
    p = os.path.join(user_base_dir(user_id), "sessions")
    ensure_dir(p)
    return p


def get_user_media_dir(user_id: int) -> str:
    p = os.path.join(user_base_dir(user_id), "media")
    ensure_dir(p)
    return p


def get_user_trash_dir(user_id: int) -> str:
    p = os.path.join(user_base_dir(user_id), "trash_sessions")
    ensure_dir(p)
    return p


def ensure_user_record(user_id: int, username: str | None = None):
    if is_owner(user_id):
        db.add_user(user_id, username, role="owner", status="active")
        return
    if is_admin(user_id):
        db.add_user(user_id, username, role="admin", status="active")
        return
    row = db.get_user(user_id)
    if not row:
        db.add_user(user_id, username, role="user", status="pending")
        return
    role = row[2] if len(row) > 2 else "user"
    status = row[3] if len(row) > 3 else "pending"
    if not role:
        db.set_user_role(user_id, "user")
    if not status:
        db.set_user_status(user_id, "pending")


def ensure_user_access(user_id: int, username: str | None = None) -> tuple[bool, str | None]:
    ensure_user_record(user_id, username=username)
    if is_owner(user_id) or is_admin(user_id):
        return True, None

    row = db.get_user(user_id)
    if not row:
        return False, "⛔ Доступ заборонено."

    status = row[3] if len(row) > 3 else "pending"
    if status == "blocked":
        return False, "⛔ Ваш доступ заблоковано."

    if not INVITE_REQUIRED:
        if status != "active":
            db.set_user_status(user_id, "active")
        return True, None

    if status != "active":
        return False, "🔐 Надішліть інвайт-код для активації доступу."

    return True, None


async def ensure_user_access_message(message: Message, silent: bool = False) -> bool:
    if not getattr(message, "from_user", None):
        return False
    user_id = int(message.from_user.id)
    ok, reason = ensure_user_access(user_id, getattr(message.from_user, "username", None))
    if ok:
        return True
    if not silent and reason:
        try:
            await message.reply(reason)
        except Exception:
            pass
    return False


async def ensure_user_access_callback(callback: CallbackQuery, silent: bool = False) -> bool:
    if not getattr(callback, "from_user", None):
        return False
    user_id = int(callback.from_user.id)
    ok, reason = ensure_user_access(user_id, getattr(callback.from_user, "username", None))
    if ok:
        return True
    if not silent and reason:
        try:
            await callback.answer(reason, show_alert=True)
        except Exception:
            pass
    return False


async def ensure_access_or_request_invite(message: Message, pre_state: dict) -> bool:
    if not getattr(message, "from_user", None):
        return False
    if (pre_state or {}).get("step") == "WAIT_INVITE_CODE":
        return True

    user_id = int(message.from_user.id)
    username = getattr(message.from_user, "username", None)
    ok, reason = ensure_user_access(user_id, username=username)
    if ok:
        return True

    auth_states[user_id] = {
        "step": "WAIT_INVITE_CODE",
        "interface_id": (pre_state or {}).get("interface_id"),
    }
    try:
        await message.reply(f"{reason}\n\nНадішліть інвайт-код одним повідомленням.")
    except Exception:
        pass
    return False


def ensure_project_access(user_id: int, p_id: int) -> bool:
    return db.is_folder_owned_by_user(user_id, p_id)


def ensure_chat_access(user_id: int, c_id: int) -> bool:
    return db.is_chat_owned_by_user(user_id, c_id)


def ensure_template_access(user_id: int, t_id: int) -> bool:
    return db.is_template_owned_by_user(user_id, t_id)


def ensure_account_access(user_id: int, phone_or_id) -> bool:
    return db.is_account_owned_by_user(user_id, phone_or_id)


def try_acquire_worker_lock(user_id: int, phone: str):
    if not LOCK_ENABLED:
        return None
    account_id = db.get_account_id(user_id, phone)
    if not account_id:
        return None
    token = os.urandom(8).hex()
    ok = db.acquire_account_lock(account_id, user_id, token)
    if not ok and LOCK_STRICT:
        return False
    if not ok:
        return None
    return (account_id, token)


def release_worker_lock(user_id: int, lock_info):
    if not LOCK_ENABLED or not lock_info:
        return
    if lock_info is False:
        return
    account_id, token = lock_info
    try:
        db.release_account_lock(account_id, user_id, token)
    except Exception:
        pass


async def ensure_log_channel_ready():
    target = LOG_CHANNEL_ID
    invite = LOG_CHANNEL_INVITE
    if not target and not invite:
        return False

    cache_key = str(target or invite)
    if log_channel_state.get("target") != cache_key:
        log_channel_state["target"] = cache_key
        log_channel_state["checked"] = False
        log_channel_state["ready"] = False
        log_channel_state["resolved_target"] = None
        log_channel_state["last_check_ts"] = 0

    now = time.time()
    if log_channel_state.get("checked") and (now - (log_channel_state.get("last_check_ts") or 0) < 60):
        return bool(log_channel_state.get("ready"))

    log_channel_state["checked"] = True
    log_channel_state["last_check_ts"] = now
    try:
        if target:
            await admin_app.get_chat(target)
            log_channel_state["ready"] = True
            log_channel_state["resolved_target"] = None
            return True
        if invite:
            chat_obj = await admin_app.get_chat(invite)
            log_channel_state["ready"] = True
            log_channel_state["resolved_target"] = getattr(chat_obj, "id", None)
            print(f"ℹ️ Log channel resolved via invite. chat_id: {getattr(chat_obj, 'id', None)}")
            return True
    except Exception as e:
        try:
            if invite:
                chat_obj = await admin_app.get_chat(invite)
                log_channel_state["ready"] = True
                log_channel_state["resolved_target"] = getattr(chat_obj, "id", None)
                print(f"ℹ️ Log channel resolved via invite. chat_id: {getattr(chat_obj, 'id', None)}")
                return True
        except Exception:
            pass

        log_channel_state["ready"] = False
        print(
            "⚠️ Log channel is not доступний для бота. "
            "Перевір, що бот доданий саме в цей канал як адмін (з правом постингу) і що LOG_CHANNEL_ID правильний. "
            f"Details: {e}"
        )
        return False


async def resolve_pm_relay_target(user_id: int):
    fallback_dm = False
    if PM_RELAY_TO_LOG_CHANNEL:
        try:
            ok = await ensure_log_channel_ready()
            if ok:
                target = get_log_target()
                if target:
                    return target, fallback_dm
        except Exception:
            pass
        if PM_RELAY_FALLBACK_DM:
            fallback_dm = True
            return int(user_id), fallback_dm
        return None, fallback_dm
    return int(user_id), fallback_dm


def should_block_send_on_welcome(result: dict) -> bool:
    if not WELCOME_SOLVER_ENABLED:
        return False
    if WELCOME_ALLOW_SEND_IF_UNVERIFIED:
        return False
    if not isinstance(result, dict):
        return False
    return bool(result.get("detected")) and not bool(result.get("clicked"))


def apply_welcome_stats(stats: dict, result: dict):
    if not isinstance(stats, dict) or not isinstance(result, dict):
        return
    if bool(result.get("detected")):
        stats["welcome_detected"] = int(stats.get("welcome_detected", 0)) + 1
    if bool(result.get("clicked")):
        stats["welcome_clicked"] = int(stats.get("welcome_clicked", 0)) + 1
        return
    if bool(result.get("detected")):
        stats["welcome_click_failed"] = int(stats.get("welcome_click_failed", 0)) + 1
        stats["welcome_unverified"] = int(stats.get("welcome_unverified", 0)) + 1


async def log_welcome_gate_result(user_id: int, phone: str, chat_title: str, chat_link: str, result: dict):
    if not isinstance(result, dict):
        return
    try:
        ok = await ensure_log_channel_ready()
        if not ok:
            return
        target = get_log_target()
        if not target:
            return
        details = str(result.get("details") or "")
        if len(details) > 180:
            details = details[:180] + "..."
        text = (
            "🧩 **Welcome Gate**\n"
            f"👤 owner: `{int(user_id)}`\n"
            f"🤖 worker: `{phone}`\n"
            f"📂 chat: `{(chat_title or '-')[:60]}`\n"
            f"🔗 link: {chat_link or '-'}\n"
            f"📌 detected: `{bool(result.get('detected'))}` | clicked: `{bool(result.get('clicked'))}`\n"
            f"🛠 method: `{result.get('method') or '-'}` | reason: `{result.get('reason') or '-'}'"
        )
        if details:
            text += f"\nℹ️ {details}"
        await admin_app.send_message(target, text, disable_web_page_preview=True)
    except Exception:
        pass


async def restore_group_engines_on_startup():
    if not ENGINE_RESTORE_ENABLED:
        return

    try:
        rows = db.list_engines_to_restore(engine_kind="group", stale_after_sec=120)
    except Exception as e:
        print(f"⚠️ restore_group_engines_on_startup list error: {e}")
        return

    if not rows:
        return

    for row in rows:
        try:
            user_id = int(row[0])
            p_id = int(row[1])
        except Exception:
            continue

        task = project_tasks.get(p_id)
        if task and not task.done():
            continue

        folder = db.get_folder_by_id(p_id, user_id=user_id)
        if not folder:
            continue

        has_content = bool(folder[3] or folder[4] or folder[7])
        if not has_content:
            continue

        try:
            folder_workers = db.get_folder_accounts_filtered(p_id, only_core=True)
        except Exception:
            folder_workers = []
        if not folder_workers:
            continue

        db.set_engine_desired_state(user_id, p_id, "group", 1)
        task = asyncio.create_task(run_targeted_engine(user_id, p_id))
        project_tasks[p_id] = task

        try:
            await admin_app.send_message(user_id, f"♻️ Відновлено engine P{p_id} після рестарту")
        except Exception:
            pass

        try:
            lo = max(0, int(ENGINE_RESTORE_STAGGER_MIN_SEC))
            hi = max(lo, int(ENGINE_RESTORE_STAGGER_MAX_SEC))
            await asyncio.sleep(random.randint(lo, hi))
        except Exception:
            pass


def get_session_lock(session_name: str) -> asyncio.Lock:
    lock = session_locks.get(session_name)
    if lock is None:
        lock = asyncio.Lock()
        session_locks[session_name] = lock
    return lock

# РЕЄСТР ЗАДАЧ: p_id -> asyncio.Task
project_tasks = {}

# РЕЄСТР ЗАДАЧ ПП: p_id -> asyncio.Task (legacy PM projects)
pm_tasks = {}

# РЕЄСТР ЗАДАЧ ПП (ГЛОБАЛЬНИЙ РЕЖИМ): user_id -> asyncio.Task
pm_global_tasks = {}

# {user_id: bool} прапорець активного процесу вступу
active_join_processes = {}

# {user_id: asyncio.Task} фонова перевірка лідів
leads_monitor_tasks = {}

# one-time handshake when worker needs a DM relay path to owner
leads_monitor_handshake_done = set()

# {(user_id, phone)} захист від паралельних перевірок одного акаунта
leads_monitor_inflight = set()

pm_relay_stats = {
    "ok": 0,
    "fallback_dm": 0,
    "drop_no_target": 0,
}


def _is_project_running(p_id: int) -> bool:
    t_group = project_tasks.get(p_id)
    t_pm = pm_tasks.get(p_id)
    return bool((t_group and not t_group.done()) or (t_pm and not t_pm.done()))


async def get_best_pm_worker(user_id: int):
    now = int(time.time())
    try:
        rows = db.cursor.execute(
            """
            SELECT phone
            FROM accounts
            WHERE user_id=?
              AND COALESCE(role, 'core')='core'
              AND COALESCE(status, 'active')='active'
              AND COALESCE(next_action_time, 0) <= ?
            """,
            (user_id, now),
        ).fetchall()
    except Exception:
        rows = []

    phones = [r[0] for r in rows if r and r[0]]
    for phone in phones:
        sess = f"session_{user_id}_{phone.replace('+', '')}"
        lock = get_session_lock(sess)
        if not lock.locked():
            return phone
    return None


async def fetch_pricenft_options(user_id: int, filter_name: str):
    print(f"\n--- СТАРТ ПАРСИНГУ МЕНЮ: {filter_name} ---")

    worker_phone = None
    try:
        row = db.cursor.execute(
            "SELECT phone FROM accounts WHERE user_id=? AND status NOT IN ('dead', 'restricted') LIMIT 1",
            (user_id,),
        ).fetchone()
        if row:
            worker_phone = row[0]
    except Exception:
        pass

    if not worker_phone:
        return None, "❌ Немає живих воркерів!"

    sess = f"session_{user_id}_{worker_phone.replace('+', '')}"
    proxy_config = None
    try:
        raw_proxy = db.get_proxy(worker_phone, user_id=user_id) if hasattr(db, "get_proxy") else None
        proxy_config = format_pyrogram_proxy(raw_proxy)
    except Exception:
        proxy_config = None
    dev_conf = (
        get_device_config(worker_phone)
        if "get_device_config" in globals()
        else {"model": "PC", "system": "Win10", "app": "4.10"}
    )

    worker = Client(
        name=sess,
        workdir=get_user_sessions_dir(user_id),
        api_id=TDESKTOP_API_ID,
        api_hash=TDESKTOP_API_HASH,
        proxy=proxy_config,
        device_model=dev_conf["model"],
        system_version=dev_conf["system"],
        app_version=dev_conf["app"],
        no_updates=True,
    )

    all_options = []

    async def safe_click(chat_id, msg_id, callback_data):
        try:
            try:
                await worker.request_callback_answer(chat_id, msg_id, callback_data, timeout=5)
            except TypeError:
                await worker.request_callback_answer(chat_id, msg_id, callback_data)
        except Exception:
            print("⚠️ Таймаут кліку (це нормально для PriceNFTbot): йдемо далі...")

    lock = get_session_lock(sess)
    async with lock:
        try:
            print(f"🔄 Підключення воркера {worker_phone}...")
            await worker.connect()
            await worker.send_message("PriceNFTbot", "/search")
            print("⏳ Чекаємо 4 сек на головне меню...")
            await asyncio.sleep(4)

            main_menu = None
            async for m in worker.get_chat_history("PriceNFTbot", limit=5):
                if getattr(m, "reply_markup", None) and hasattr(m.reply_markup, "inline_keyboard"):
                    main_menu = m
                    break

            if not main_menu:
                return None, "❌ Меню не знайдено."

            print(f"🔘 Тиснемо кнопку '{filter_name}'...")
            clicked = False
            for r in main_menu.reply_markup.inline_keyboard:
                for b in r:
                    if filter_name.lower() in getattr(b, "text", "").lower():
                        await safe_click(main_menu.chat.id, main_menu.id, b.callback_data)
                        clicked = True
                        break
                if clicked:
                    break

            if not clicked:
                return None, f"❌ Кнопку '{filter_name}' не знайдено."

            print("⏳ Чекаємо відкриття підменю...")
            menu_changed = False
            for _ in range(12):
                await asyncio.sleep(1)
                async for m in worker.get_chat_history("PriceNFTbot", limit=1):
                    if getattr(m, "reply_markup", None) and hasattr(m.reply_markup, "inline_keyboard"):
                        has_search = any(
                            "Найти" in getattr(btn, "text", "")
                            for row in m.reply_markup.inline_keyboard
                            for btn in row
                        )
                        if not has_search:
                            menu_changed = True
                            break
                if menu_changed:
                    break

            if not menu_changed:
                return None, "❌ @PriceNFTbot не віддав меню. Спробуй ще раз."

            await asyncio.sleep(1.5)

            print("🚀 Починаю збір варіантів...")
            ignore_list = [
                "Назад",
                "🔙",
                "⬅️",
                "🔍 Найти",
                "Сбросить",
                "Модель",
                "Фон",
                "Узор",
            ]

            for page_num in range(15):
                print(f"📄 Читаємо сторінку {page_num + 1}...")
                current_menu = None
                async for m in worker.get_chat_history("PriceNFTbot", limit=2):
                    if getattr(m, "reply_markup", None) and hasattr(m.reply_markup, "inline_keyboard"):
                        current_menu = m
                        break

                if not current_menu:
                    break

                has_next = False
                next_btn_data = None

                for row in current_menu.reply_markup.inline_keyboard:
                    for btn in row:
                        txt = getattr(btn, "text", "")
                        if "➡️" in txt:
                            has_next = True
                            next_btn_data = btn.callback_data
                        elif txt and not any(ign in txt for ign in ignore_list):
                            if txt not in all_options:
                                all_options.append(txt)

                if has_next and next_btn_data:
                    print("➡️ Гортаю далі...")
                    await safe_click(current_menu.chat.id, current_menu.id, next_btn_data)
                    await asyncio.sleep(2.5)
                else:
                    break

            print(f"🎯 Успішно зібрано {len(all_options)} варіантів!")
            return all_options, None

        except Exception as e:
            return None, f"Помилка: {str(e)}"
        finally:
            try:
                await worker.disconnect()
            except Exception:
                pass

# Глобальний стан монітора
monitor_state = {
    "active": False,
    "msg_id": None,
    "user_id": None,
    "statuses": {},
    "stats": {
        "sent": 0,
        "errors": 0,
        "due_chats": 0,
        "queue_size": 0,
        "skipped_own_last_msg": 0,
        "welcome_detected": 0,
        "welcome_clicked": 0,
        "welcome_unverified": 0,
        "welcome_click_failed": 0,
    },
    "worker_limits": {},
}

worker_hour_caps: dict[tuple[int, str], int] = {}
worker_hour_window: dict[tuple[int, str], list[int]] = {}
worker_risk_window: dict[tuple[int, str], list[int]] = {}


def _worker_key(user_id: int, phone: str) -> tuple[int, str]:
    return int(user_id), str(phone)


def compute_chat_interval(total_chats: int) -> int:
    if int(total_chats or 0) <= int(SCHEDULER_SMALL_CHAT_THRESHOLD):
        mins = random.randint(int(SCHEDULER_SMALL_MIN_INTERVAL_MIN), int(SCHEDULER_SMALL_MAX_INTERVAL_MIN))
    else:
        mins = random.randint(int(SCHEDULER_LARGE_MIN_INTERVAL_MIN), int(SCHEDULER_LARGE_MAX_INTERVAL_MIN))
    return int(mins * 60)


def compute_skip_backoff() -> int:
    hours = random.randint(int(SCHEDULER_SKIP_BACKOFF_MIN_HOURS), int(SCHEDULER_SKIP_BACKOFF_MAX_HOURS))
    jitter = random.randint(0, 900)
    return int(hours * 3600 + jitter)


def _next_hour_ts(now_ts: int) -> int:
    return int((now_ts // 3600 + 1) * 3600)


def _next_day_ts(now_ts: int) -> int:
    dt = datetime.datetime.fromtimestamp(int(now_ts))
    nd = (dt + datetime.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return int(nd.timestamp())


def _get_hour_cap(user_id: int, phone: str) -> int:
    key = _worker_key(user_id, phone)
    if key not in worker_hour_caps:
        lo = max(1, int(WORKER_HOURLY_CAP_MIN))
        hi = max(lo, int(WORKER_HOURLY_CAP_MAX))
        worker_hour_caps[key] = random.randint(lo, hi)
    return worker_hour_caps[key]


def is_worker_rate_limited(user_id: int, phone: str, now_ts: int | None = None):
    now_ts = int(now_ts or time.time())
    key = _worker_key(user_id, phone)

    hour_points = [t for t in worker_hour_window.get(key, []) if now_ts - int(t) < 3600]
    worker_hour_window[key] = hour_points
    hour_cap = _get_hour_cap(user_id, phone)
    if len(hour_points) >= hour_cap:
        until = _next_hour_ts(now_ts)
        return True, "hourly", max(1, until - now_ts), hour_cap, len(hour_points), until

    day_start = datetime.datetime.fromtimestamp(now_ts).timetuple().tm_yday
    daily_row = db.execute_read_one(
        "SELECT COALESCE(daily_sent_count,0), COALESCE(last_reset_day,0) FROM accounts WHERE user_id=? AND phone=?",
        (user_id, phone),
    )
    daily_sent = int(daily_row[0] or 0) if daily_row else 0
    last_reset_day = int(daily_row[1] or 0) if daily_row else 0
    if last_reset_day != day_start:
        daily_sent = 0
        db.execute_write(
            "UPDATE accounts SET daily_sent_count=0, last_reset_day=? WHERE user_id=? AND phone=?",
            (day_start, user_id, phone),
        )

    if daily_sent >= int(WORKER_DAILY_CAP):
        until = _next_day_ts(now_ts)
        return True, "daily", max(1, until - now_ts), hour_cap, len(hour_points), until

    return False, "", 0, hour_cap, len(hour_points), 0


def register_worker_send(user_id: int, phone: str, ts: int | None = None):
    ts = int(ts or time.time())
    key = _worker_key(user_id, phone)
    buf = worker_hour_window.get(key, [])
    buf.append(ts)
    worker_hour_window[key] = [t for t in buf if ts - int(t) < 3600]


def _is_risky_error(err_msg: str) -> bool:
    s = str(err_msg or "").upper()
    risky_markers = (
        "FLOOD_WAIT",
        "PEER_FLOOD",
        "USER_RESTRICTED",
        "USER_BANNED",
        "SPAM",
        "RESTRICTED",
    )
    ignored_markers = (
        "CHAT_WRITE_FORBIDDEN",
        "CHAT_ADMIN_REQUIRED",
        "CHAT_RESTRICTED",
        "USER_BANNED_IN_CHANNEL",
        "PEER_ID_INVALID",
        "CHANNEL_INVALID",
        "USERNAME NOT FOUND",
        "NOT_PARTICIPANT",
    )
    if any(x in s for x in ignored_markers):
        return False
    return any(x in s for x in risky_markers)


def register_risky_error(user_id: int, phone: str, err_msg: str, now_ts: int | None = None):
    now_ts = int(now_ts or time.time())
    if not _is_risky_error(err_msg):
        key = _worker_key(user_id, phone)
        points = [t for t in worker_risk_window.get(key, []) if now_ts - int(t) <= int(WORKER_RISK_WINDOW_SEC)]
        worker_risk_window[key] = points
        return False, len(points), 0

    key = _worker_key(user_id, phone)
    points = [t for t in worker_risk_window.get(key, []) if now_ts - int(t) <= int(WORKER_RISK_WINDOW_SEC)]
    points.append(now_ts)
    worker_risk_window[key] = points
    count = len(points)
    if count < int(WORKER_RISK_THRESHOLD):
        return False, count, 0

    cooldown = random.randint(int(WORKER_RISK_COOLDOWN_MIN_SEC), int(WORKER_RISK_COOLDOWN_MAX_SEC))
    until = now_ts + cooldown
    db.execute_write(
        "UPDATE accounts SET next_action_time=? WHERE user_id=? AND phone=?",
        (until, user_id, phone),
    )
    worker_risk_window[key] = []
    return True, count, cooldown


async def monitor_loop(client):
    last_update_time = 0
    last_rendered_content = ""
    UPDATE_INTERVAL = 6  # Оновлювати не частіше ніж раз на 6 секунд

    while monitor_state["active"]:
        if not monitor_state["msg_id"]:
            await asyncio.sleep(1)
            continue

        # 1. Будуємо "чистий" контент для перевірки змін (БЕЗ ЧАСУ)
        base_text = "📺 **LIVE DASHBOARD**\n"
        base_text += (
            f"✅ Надіслано: **{monitor_state['stats']['sent']}** | "
            f"❌ Помилок: **{monitor_state['stats']['errors']}**\n"
        )
        base_text += (
            f"📦 Черга: **{monitor_state['stats'].get('queue_size', 0)}** | "
            f"⏰ Due: **{monitor_state['stats'].get('due_chats', 0)}** | "
            f"🪜 Skip-own: **{monitor_state['stats'].get('skipped_own_last_msg', 0)}**\n"
        )
        base_text += (
            f"🧩 Welcome d/c/u/f: "
            f"**{monitor_state['stats'].get('welcome_detected', 0)}**/"
            f"**{monitor_state['stats'].get('welcome_clicked', 0)}**/"
            f"**{monitor_state['stats'].get('welcome_unverified', 0)}**/"
            f"**{monitor_state['stats'].get('welcome_click_failed', 0)}**\n"
        )
        base_text += "▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"

        for phone, status in sorted(monitor_state["statuses"].items()):
            short_phone = f"{phone[:4]}...{phone[-2:]}"
            lim = monitor_state.get("worker_limits", {}).get(phone, {})
            if lim:
                base_text += (
                    f"🤖 `{short_phone}`: {status} | "
                    f"H:{lim.get('hour_left', 0)}/{lim.get('hour_cap', 0)} "
                    f"D:{lim.get('daily_left', 0)}/{lim.get('daily_cap', 0)} "
                    f"R:{lim.get('risk_count', 0)}\n"
                )
            else:
                base_text += f"🤖 `{short_phone}`: {status}\n"

        base_text += "▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"

        now = time.time()

        # 2. Перевіряємо: чи змінився контент І чи пройшов ліміт часу
        if base_text != last_rendered_content:
            if now - last_update_time >= UPDATE_INTERVAL:

                # 3. Додаємо час тільки перед самою відправкою
                final_text = base_text + f"⏳ _Оновлюється при змінах (інтервал {UPDATE_INTERVAL}с)_\n🕒 {datetime.datetime.now().strftime('%H:%M:%S')}"

                try:
                    await client.edit_message_text(
                        chat_id=monitor_state["user_id"],
                        message_id=monitor_state["msg_id"],
                        text=final_text,
                    )
                    # Оновлюємо кеш змін та таймер тільки у разі успішної відправки
                    last_rendered_content = base_text
                    last_update_time = time.time()

                except MessageNotModified:
                    # Якщо Telegram каже, що текст не змінився - просто оновлюємо кеш, щоб не спамити
                    last_rendered_content = base_text
                    last_update_time = time.time()

                except Exception as e:
                    err_s = str(e)
                    if (
                        "MESSAGE_ID_INVALID" in err_s
                        or "message to edit not found" in err_s.lower()
                    ):
                        # Якщо повідомлення випадково видалили - створюємо нове
                        try:
                            new_msg = await client.send_message(monitor_state["user_id"], final_text)
                            monitor_state["msg_id"] = new_msg.id
                            last_rendered_content = base_text
                            last_update_time = time.time()
                        except Exception:
                            pass
                    else:
                        print(f"⚠️ monitor_loop edit failed: {e}")

        # Перевіряємо наявність змін кожну секунду (швидка реакція, але без спаму API)
        await asyncio.sleep(1)


def set_worker_status(phone, text):
    monitor_state["statuses"][phone] = text

# --- GARBAGE COLLECTOR ---
async def run_garbage_collector(user_id):
    """
    Фоновий процес перевірки здоров'я сесій.
    1. Очищає старе сміття (>30 днів).
    2. Перевіряє активні акаунти на валідність.
    """
    # 1. Створюємо папку для сміття, якщо немає
    trash_dir = get_user_trash_dir(user_id)

    # 2. AUTO-CLEAN: Видаляємо файли старше 30 днів
    now = time.time()
    cutoff = 30 * 86400 # 30 днів у секундах
    
    try:
        for f in os.listdir(trash_dir):
            path = os.path.join(trash_dir, f)
            if os.path.isfile(path):
                # Якщо файл старий - видаляємо назавжди
                if now - os.path.getmtime(path) > cutoff:
                    os.remove(path)
    except Exception as e:
        print(f"Trash Clean Error: {e}")

    # 3. SESSION CHECK: Перевірка живих акаунтів
    accounts = db.get_active_accounts(user_id)
    # Перевіряємо тільки ті, що ще не 'dead'
    to_check = [acc for acc in accounts if acc[2] != 'dead']
    
    if not to_check:
        return

    # Сповіщаємо в лог (але не юзеру, щоб не спамити)
    print(f"🧹 GC: Checking {len(to_check)} sessions in background...")

    for acc in to_check:
        phone = acc[0]
        sess_name = f"session_{user_id}_{phone.replace('+', '')}"
        sess_path = os.path.join(get_user_sessions_dir(user_id), f"{sess_name}.session")

        # Якщо файлу немає фізично - це помилка бази
        if not os.path.exists(sess_path):
            db.update_account_status(phone, 'dead', "File Lost", user_id=user_id)
            continue

        lock = get_session_lock(sess_name)
        if lock.locked():
            continue

        async with lock:
            proxy_config = None
            try:
                raw_proxy = db.get_proxy(phone, user_id=user_id)
                proxy_config = format_pyrogram_proxy(raw_proxy)
            except Exception:
                proxy_config = None

            dev_conf = get_device_config(phone)
            client = Client(
                name=sess_name,
                workdir=get_user_sessions_dir(user_id),
                api_id=TDESKTOP_API_ID,
                api_hash=TDESKTOP_API_HASH,
                proxy=proxy_config,
                device_model=dev_conf["model"],
                system_version=dev_conf["system"],
                app_version=dev_conf["app"],
            )

            try:
                await asyncio.wait_for(client.connect(), timeout=15)
                await asyncio.wait_for(client.get_me(), timeout=15)
                try:
                    await asyncio.wait_for(client.disconnect(), timeout=10)
                except Exception:
                    pass

            except asyncio.TimeoutError:
                print(f"⏳ GC timeout for {phone}. Skipping.")
                try:
                    await asyncio.wait_for(client.disconnect(), timeout=5)
                except Exception:
                    pass
                continue

            except (AuthKeyUnregistered, SessionRevoked, UserDeactivated):
                print(f"💀 Session {phone} died. Moving to trash.")

                try:
                    shutil.move(sess_path, os.path.join(trash_dir, f"{sess_name}.session"))
                except Exception as e:
                    print(f"Move Error: {e}")

                db.update_account_status(phone, 'dead', "Session Revoked", user_id=user_id)

                try:
                    await admin_app.send_message(
                        user_id,
                        f"⚠️ **Втрата бійця!**\n\nСесія `{phone}` більше не дійсна (розлогінена).\n📁 Файл переміщено в кошик `{get_user_trash_dir(user_id)}`.",
                    )
                except Exception:
                    pass

            except Exception as e:
                print(f"Check Error {phone}: {e}")
                try:
                    await asyncio.wait_for(client.disconnect(), timeout=5)
                except Exception:
                    pass
        
        # Пауза між перевірками, щоб не вантажити сервер
        await asyncio.sleep(2)
        
    print("🧹 GC: Check finished.")

# --- OWNER TOOLS ---
async def run_owner_sessions_audit(owner_id: int, *, status_msg_id: int | None = None):
    """
    Manual session audit for OWNER.
    Reports which accounts are still authorized vs. kicked (revoked/unregistered).
    Does not modify DB state (GC does that automatically per-user).
    """
    if not is_owner(owner_id):
        return

    try:
        rows = db.execute_read_all(
            "SELECT user_id, phone, COALESCE(username, ''), COALESCE(status, 'active'), COALESCE(next_action_time, 0) "
            "FROM accounts ORDER BY user_id ASC, phone ASC"
        )
    except Exception:
        rows = []

    total = len(rows or [])
    if total == 0:
        try:
            if status_msg_id:
                await admin_app.edit_message_text(owner_id, status_msg_id, "🤷‍♂️ Акаунтів у базі немає.", reply_markup=owner_admin_panel_kb())
            else:
                await admin_app.send_message(owner_id, "🤷‍♂️ Акаунтів у базі немає.", reply_markup=owner_admin_panel_kb())
        except Exception:
            pass
        return

    async def _set_status(text: str):
        try:
            if status_msg_id:
                await admin_app.edit_message_text(owner_id, status_msg_id, text, reply_markup=owner_admin_panel_kb())
            else:
                await admin_app.send_message(owner_id, text, reply_markup=owner_admin_panel_kb())
        except Exception:
            pass

    await _set_status(f"🧾 **Перевіряю сесії...**\nАкаунтів: `{total}`\n(Це може зайняти кілька хвилин)")

    sem = asyncio.Semaphore(5)

    async def _check_one(r):
        try:
            target_user_id = int(r[0])
            phone = str(r[1] or "")
            db_username = str(r[2] or "")
            db_status = str(r[3] or "active")
            next_action_time = int(r[4] or 0)
        except Exception:
            return ("err", "?", 0, "", "", "bad_row")

        sess_name = f"session_{target_user_id}_{phone.replace('+', '')}"
        sess_path = os.path.join(get_user_sessions_dir(target_user_id), f"{sess_name}.session")

        if not phone:
            return ("err", "?", target_user_id, phone, db_username, "empty_phone")

        if not os.path.exists(sess_path):
            return ("dead", "file_missing", target_user_id, phone, db_username, db_status)

        lock = get_session_lock(sess_name)
        if lock.locked():
            return ("busy", "locked", target_user_id, phone, db_username, db_status)

        async with sem:
            async with lock:
                proxy_config = None
                try:
                    raw_proxy = db.get_proxy(phone, user_id=target_user_id)
                    proxy_config = format_pyrogram_proxy(raw_proxy)
                except Exception:
                    proxy_config = None

                dev_conf = get_device_config(phone)
                client = Client(
                    name=sess_name,
                    workdir=get_user_sessions_dir(target_user_id),
                    api_id=TDESKTOP_API_ID,
                    api_hash=TDESKTOP_API_HASH,
                    no_updates=True,
                    sleep_threshold=60,
                    proxy=proxy_config,
                    device_model=dev_conf["model"],
                    system_version=dev_conf["system"],
                    app_version=dev_conf["app"],
                )

                try:
                    await asyncio.wait_for(client.connect(), timeout=15)
                    me = await asyncio.wait_for(client.get_me(), timeout=15)
                    return ("ok", str(getattr(me, "id", "")), target_user_id, phone, (getattr(me, "username", "") or ""), db_status)
                except asyncio.TimeoutError:
                    return ("err", "timeout", target_user_id, phone, db_username, db_status)
                except (AuthKeyUnregistered, SessionRevoked, UserDeactivated):
                    return ("dead", "revoked", target_user_id, phone, db_username, db_status)
                except Exception as e:
                    err = str(e)[:160].replace("\n", " ").strip()
                    return ("err", err or "error", target_user_id, phone, db_username, db_status)
                finally:
                    try:
                        await asyncio.wait_for(client.disconnect(), timeout=8)
                    except Exception:
                        pass

    tasks = [asyncio.create_task(_check_one(r)) for r in (rows or [])]
    results = await asyncio.gather(*tasks, return_exceptions=False)

    ok = [x for x in results if x and x[0] == "ok"]
    dead = [x for x in results if x and x[0] == "dead"]
    busy = [x for x in results if x and x[0] == "busy"]
    err = [x for x in results if x and x[0] == "err"]

    summary = (
        "🧾 **Перевірка сесій завершена**\n"
        f"Акаунтів: `{total}`\n"
        f"✅ OK: `{len(ok)}` | 💀 Викинуло: `{len(dead)}` | ⏳ Зайняті: `{len(busy)}` | ⚠️ Помилки: `{len(err)}`"
    )

    def _fmt_line(x):
        kind, info, target_user_id, phone, uname, db_status = x
        u = uname or "-"
        if u and not u.startswith("@") and u != "-":
            u = f"@{u}"
        return f"{phone} | user `{target_user_id}` | {u} | db `{db_status}` | {info}"

    lines = [summary, "", "✅ OK:"]
    for x in ok[:80]:
        lines.append(_fmt_line(x))
    lines.append("")
    lines.append("💀 Викинуло:")
    for x in dead[:200]:
        lines.append(_fmt_line(x))
    if busy:
        lines.append("")
        lines.append("⏳ Зайняті (пропущено):")
        for x in busy[:200]:
            lines.append(_fmt_line(x))
    if err:
        lines.append("")
        lines.append("⚠️ Помилки (перевірити проксі/мережу):")
        for x in err[:200]:
            lines.append(_fmt_line(x))

    report = "\n".join(lines).strip()
    # If too long for a message, send as a file.
    if len(report) > 3800:
        try:
            bio = io.BytesIO(report.encode("utf-8", errors="replace"))
            bio.name = f"sessions_audit_{int(time.time())}.txt"
            await admin_app.send_document(owner_id, document=bio, caption=summary)
        except Exception:
            try:
                await admin_app.send_message(owner_id, summary)
            except Exception:
                pass
        try:
            if status_msg_id:
                await admin_app.edit_message_text(owner_id, status_msg_id, summary, reply_markup=owner_admin_panel_kb())
        except Exception:
            pass
        return

    await _set_status(report)

# --- HELPER FUNCTIONS ---

async def safe_delete(message: Message):
    """Видаляє повідомлення без помилок"""
    try:
        await message.delete()
    except Exception:
        pass

async def refresh_interface(user_id, text, reply_markup):
    """
    Розумне оновлення інтерфейсу.
    1. Пробує просто змінити текст (швидко і плавно).
    2. Якщо не виходить (зміна типу контенту або старе повідомлення) — перестворює вікно.
    """
    state = auth_states.get(user_id, {})
    last_msg_id = state.get("interface_id")
    
    # Якщо інтерфейсу немає — створюємо
    if not last_msg_id:
        msg = await admin_app.send_message(user_id, text, reply_markup=reply_markup)
        if user_id not in auth_states: auth_states[user_id] = {}
        auth_states[user_id]["interface_id"] = msg.id
        return

    try:
        # Спроба 1: Редагування (найплавніший варіант)
        await admin_app.edit_message_text(
            chat_id=user_id, 
            message_id=last_msg_id, 
            text=text, 
            reply_markup=reply_markup
        )
    except MessageNotModified:
        return # Текст не змінився, ігноруємо (Debounce)
    except Exception:
        # Спроба 2: Якщо редагування неможливе (напр. перехід Текст -> Фото)
        # Видаляємо старе повідомлення, щоб не було сміття
        try: await admin_app.delete_messages(user_id, last_msg_id)
        except: pass
        
        # Надсилаємо нове
        msg = await admin_app.send_message(user_id, text, reply_markup=reply_markup)
        auth_states[user_id]["interface_id"] = msg.id


async def open_project_view(user_id, p_id):
    """
    CLEAN VIEW (FINAL):
    Тільки Inline-навігація. Жодних зайвих повідомлень.
    """
    state = auth_states.get(user_id, {})
    if state.get("interface_id"):
        try:
            await admin_app.delete_messages(user_id, state["interface_id"])
        except Exception:
            pass

    if state.get("nav_msg_id"):
        try:
            await admin_app.delete_messages(user_id, state["nav_msg_id"])
        except Exception:
            pass

    folder = db.get_folder_by_id(p_id, user_id=user_id)
    if not folder:
        return

    chat_total = 0
    active_chats = 0
    quarantine_chats = 0
    premium_chats = 0
    dead_chats = 0
    try:
        stats = db.get_group_stats(p_id)
        chat_total = int(stats.get("total", 0))
        active_chats = int(stats.get("active", 0))
        quarantine_chats = int(stats.get("quarantine", 0))
        premium_chats = int(stats.get("premium", 0))
        dead_chats = int(stats.get("dead", 0))
    except Exception:
        pass
    workers_data = db.cursor.execute(
        """
        SELECT a.phone, a.role, a.status
        FROM folder_accounts fa
        JOIN accounts a ON fa.account_id = a.id
        WHERE fa.folder_id = ? AND a.status != 'dead'
        """,
        (p_id,),
    ).fetchall()

    core_workers = [w for w in workers_data if w[1] == "core"]
    reserve_workers = [w for w in workers_data if w[1] == "reserve"]
    num_core = len(core_workers)

    if num_core > 0:
        per_worker = active_chats // num_core
        dist_info = f"📊 **Розподіл:** ~{per_worker} груп/акк"
    else:
        dist_info = "⚠️ **Немає активних воркерів!**"

    stats_text = (
        f"⚙️ **ПАНЕЛЬ КЕРУВАННЯ**\n"
        f"📁 Проєкт: **{folder[2]}**\n"
        f"▬▬▬▬▬▬▬▬▬▬▬\n"
        f"📊 **Матриця бази груп:**\n"
        f"└ Всього: `{chat_total}`\n"
        f"└ 🟢 Активні: `{active_chats}`\n"
        f"└ 🟡 Карантин: `{quarantine_chats}`\n"
        f"└ 🟠 Premium: `{premium_chats}`\n"
        f"└ 🔴 Мертві: `{dead_chats}`\n"
        f"---\n"
        f"👥 Воркери: {len(core_workers)} Активних | {len(reserve_workers)} Резерв\n"
        f"{dist_info}\n"
        f"🟢 Статус: Готовий до запуску"
    )

    if core_workers and active_chats > 0:
        stats_text += "\n\n📝 **Черга роботи:**\n"
        for i, w in enumerate(core_workers):
            start_idx = i * (active_chats // num_core) + min(i, active_chats % num_core)
            end_idx = (i + 1) * (active_chats // num_core) + min(i + 1, active_chats % num_core)
            stats_text += f"🟢 `{w[0]}`: чати {start_idx + 1} — {end_idx}\n"

    if reserve_workers:
        stats_text += "\n🟠 **У резерві:** " + ", ".join([f"`{w[0]}`" for w in reserve_workers])

    t_group = project_tasks.get(p_id)
    t_pm = pm_tasks.get(p_id)
    is_active = bool((t_group and not t_group.done()) or (t_pm and not t_pm.done()))

    msg = await admin_app.send_message(
        user_id,
        stats_text,
        reply_markup=project_dashboard_kb(p_id, is_running=is_active),
    )

    auth_states[user_id] = {
        "interface_id": msg.id,
        "current_project_id": p_id,
    }

def cleanup_state(user_id):
    """Очищає стани, але зберігає посилання на останнє повідомлення"""
    interface_id = None
    if user_id in auth_states:
        interface_id = auth_states[user_id].get("interface_id")
        # Якщо був активний клієнт авторизації - відключаємо
        if "client" in auth_states[user_id]:
            asyncio.create_task(auth_states[user_id]["client"].disconnect())
    
    # Скидаємо все, але повертаємо interface_id
    auth_states[user_id] = {"interface_id": interface_id}

# --- КЛАВІАТУРИ ---

def main_menu_kb(user_id):
    mode = auth_states.get(user_id, {}).get("global_mode", "group")
    admin_row = [[KeyboardButton("🛡 Admin Panel")]] if is_owner(user_id) else []

    if mode == "pm":
        rows = [
            [KeyboardButton("🔍 Пошук"), KeyboardButton("📂 Мої Акаунти")],
            [KeyboardButton("📝 Текст розсилки"), KeyboardButton("📋 Статистика ЛС")],
            [KeyboardButton("📢 Перейти до Груп")],
        ] + admin_row
        return ReplyKeyboardMarkup(rows, resize_keyboard=True)

    rows = [
        [KeyboardButton("📁 Мої Проєкти"), KeyboardButton("📂 Мої Акаунти")],
        [KeyboardButton("➕ Додати акаунт"), KeyboardButton("📊 Статистика")],
    ] + admin_row
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def owner_admin_panel_kb():
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🎟 Створити одноразовий інвайт", callback_data="owner:invite:create_prompt")],
            [InlineKeyboardButton("📋 Список інвайтів", callback_data="owner:invite:list")],
            [InlineKeyboardButton("♻️ Відкликати інвайт", callback_data="owner:invite:revoke_prompt")],
            [InlineKeyboardButton("👥 Список користувачів", callback_data="owner:users:list")],
            [InlineKeyboardButton("🚫 Заблокувати користувача", callback_data="owner:user:block_prompt")],
            [InlineKeyboardButton("✅ Розблокувати користувача", callback_data="owner:user:unblock_prompt")],
            [InlineKeyboardButton("🔓 Зняти lock з воркера", callback_data="owner:worker:unlock_prompt")],
            [InlineKeyboardButton("🧾 Перевірити сесії акаунтів", callback_data="owner:sessions:check")],
            [InlineKeyboardButton("🔙 Назад", callback_data="owner:back")],
        ]
    )


def owner_panel_back_kb():
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("🔙 До Admin Panel", callback_data="owner:panel")]]
    )


def format_owner_invites(limit: int = 20) -> str:
    rows = db.list_invites()[:limit]
    if not rows:
        return "🎟 Інвайтів поки немає."
    lines = ["🎟 **Останні інвайти**"]
    for code, created_by, created_at, expires_at, uses_limit, uses_count, revoked, used_by, used_at in rows:
        exp = str(expires_at) if expires_at else "-"
        used = str(used_by) if used_by else "-"
        lines.append(
            f"`{code}` | `{uses_count}/{uses_limit}` | revoked `{revoked}` | by `{created_by}` | exp `{exp}` | used `{used}`"
        )
    return "\n".join(lines)


def format_owner_users(limit: int = 50) -> str:
    rows = db.list_users()[:limit]
    if not rows:
        return "👥 Користувачів поки немає."
    lines = ["👥 **Користувачі**"]
    for user_id, username, role, status, joined_at, access_granted_at in rows:
        lines.append(f"`{user_id}` @{username or '-'} | `{role}` | `{status}`")
    return "\n".join(lines)

def account_control_kb(phone):
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton(f"🌐 Проксі ({phone})"), KeyboardButton(f"♻️ Перевірити проксі ({phone})")],
            [KeyboardButton(f"🏥 Перевірити спам ({phone})")],
            [KeyboardButton(f"🗑 Видалити ({phone})"), KeyboardButton("🔙 Назад")]
        ], resize_keyboard=True
    )

def project_card_kb(p_id):
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton(f"📝 Контент розсилки P{p_id}"), KeyboardButton(f"🖼 Фото розсилки P{p_id}")],
            [KeyboardButton(f"📋 Список груп P{p_id}"), KeyboardButton(f"👥 Воркери P{p_id}")],
            [KeyboardButton(f"🚀 Запустити вступ P{p_id}"), KeyboardButton(f"🚀 Запустити розсилку P{p_id}")],
            [KeyboardButton(f"🔙 Назад до P{p_id}"), KeyboardButton("🔙 Назад до списку")],
        ],
        resize_keyboard=True,
    )
    
def get_project_workers_kb(user_id, p_id):
    accounts = db.cursor.execute(
        "SELECT phone, role, status, next_action_time, proxy_ip FROM accounts WHERE user_id=? AND status != 'dead'",
        (user_id,),
    ).fetchall()

    folder_workers = [w[0] for w in db.get_folder_accounts(p_id)]

    btns = []
    now = int(time.time())

    for acc in accounts:
        phone, role, status, next_act, proxy_ip = acc
        is_attached = phone in folder_workers

        proxy_icon = "🌍" if proxy_ip else ""

        if not is_attached:
            status_icon = "❌"
        else:
            if status == "floodwait" and next_act and next_act > now:
                status_icon = "🟡"
            elif role == "reserve":
                status_icon = "🟠"
            else:
                status_icon = "✅"

        label = f"{status_icon} {phone} {proxy_icon}".strip()
        btns.append([InlineKeyboardButton(label, callback_data=f"proj:w_cycle:{p_id}:{phone}")])

    btns.append([InlineKeyboardButton("🔙 Назад", callback_data=f"proj:menu:{p_id}")])
    return InlineKeyboardMarkup(btns)

def project_dashboard_kb(p_id, is_running=False, project_type="group"):
    join_mode = 1
    dist_mode = 0
    try:
        row = db.cursor.execute(
            "SELECT COALESCE(join_mode, 1), COALESCE(dist_mode, 0), project_type FROM folders WHERE id=?",
            (p_id,),
        ).fetchone()
        if row:
            join_mode = int(row[0])
            dist_mode = int(row[1])
            project_type = row[2] or "group"
    except Exception:
        pass

    run_text = "🛑 ЗУПИНИТИ РОЗСИЛКУ" if is_running else "🚀 ЗАПУСТИТИ РОЗСИЛКУ"
    run_data = f"proj:stop:{p_id}" if is_running else f"proj:run:{p_id}"
    dist_text = "Розподіл: 🟢 ON" if dist_mode else "Розподіл: 🔴 OFF"

    if project_type == "group":
        join_text = "Вступ: 🟢 ON" if join_mode else "Вступ: 🔴 OFF"
        return InlineKeyboardMarkup(
            [
                [InlineKeyboardButton("📝 Редагувати текст", callback_data=f"proj:edit_content:{p_id}")],
                [
                    InlineKeyboardButton("👥 Воркери", callback_data=f"proj:workers:{p_id}"),
                    InlineKeyboardButton("📋 База груп", callback_data=f"proj:chats:{p_id}:1"),
                ],
                [InlineKeyboardButton("🔎 Пошук нових груп", callback_data=f"proj:search:{p_id}")],
                [
                    InlineKeyboardButton(join_text, callback_data=f"proj:toggle_join:{p_id}"),
                    InlineKeyboardButton(dist_text, callback_data=f"proj:toggle_dist:{p_id}"),
                ],
                [
                    InlineKeyboardButton("🛠 Інструменти", callback_data=f"proj:tools:{p_id}"),
                    InlineKeyboardButton("📊 Статистика", callback_data=f"proj:chats_stats:{p_id}"),
                ],
                [InlineKeyboardButton(run_text, callback_data=run_data)],
                [InlineKeyboardButton("🔙 Назад до списку", callback_data="nav:back_to_list")],
            ]
        )

    run_text_pm = "🛑 Зупинити процес" if is_running else "🚀 ЗАПУСТИТИ ПОШУК + РОЗСИЛКУ"
    run_data_pm = f"pm:stop:{p_id}" if is_running else f"pm:run:{p_id}"

    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("📝 Повідомлення (Текст/Фото)", callback_data=f"pm:edit_content:{p_id}")],
            [InlineKeyboardButton("⚙️ Налаштувати фільтри (@PriceNFTbot)", callback_data=f"pm:filters:{p_id}")],
            [
                InlineKeyboardButton("📋 База (Кому відправили)", callback_data=f"pm:stats:{p_id}"),
                InlineKeyboardButton("👥 Воркери", callback_data=f"pm:workers:{p_id}"),
            ],
            [InlineKeyboardButton(run_text_pm, callback_data=run_data_pm)],
            [InlineKeyboardButton("🔙 Назад до списку", callback_data="nav:back_to_list")],
        ]
    )

def edit_mode_kb(p_id):
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("📂 Завантажити Шаблон", callback_data=f"tmpl:load_menu:{p_id}")],
            [InlineKeyboardButton("💾 Зберегти як Шаблон", callback_data=f"tmpl:save_as:{p_id}")],
            [InlineKeyboardButton("🔙 Назад до Проєкту", callback_data=f"proj:open:{p_id}")],
        ]
    )

def projects_list_kb(projects):
    btns = [[KeyboardButton(f"📂 {p[1]}")] for p in projects]
    btns.append([KeyboardButton("➕ Створити проєкт"), KeyboardButton("🔙 Назад")])
    return ReplyKeyboardMarkup(btns, resize_keyboard=True)

def project_nav_kb():
    return ReplyKeyboardMarkup([[KeyboardButton("🔙 Назад до списку")]], resize_keyboard=True)

def content_control_kb(p_id):
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✏️ Змінити текст", callback_data=f"edit:text:{p_id}"),
                InlineKeyboardButton("🖼 Змінити фото", callback_data=f"edit:photo:{p_id}"),
            ],
            [
                InlineKeyboardButton("📂 Завантажити з шаблону", callback_data=f"tmpl:load_menu:{p_id}"),
                InlineKeyboardButton("💾 Зберегти як шаблон", callback_data=f"tmpl:save_as:{p_id}"),
            ]
        ]
    )

def dashboard_control_kb(p_id, is_running=False):
    return project_dashboard_kb(p_id, is_running=is_running)

def chats_page_kb(p_id, page, chats, total_count, select_mode=False, selected_ids=None):
    if selected_ids is None:
        selected_ids = set()

    buttons = []

    # 1. Кнопки груп (Звичайні або з галочками)
    for chat in chats:
        c_id, title, link, is_special = chat

        if select_mode:
            # РЕЖИМ ВИБОРУ
            is_selected = c_id in selected_ids
            mark = "✅" if is_selected else "⬜️"
            # Клік перемикає галочку (toggle)
            buttons.append(
                [InlineKeyboardButton(f"{mark} {title}", callback_data=f"chat:toggle:{c_id}:{p_id}:{page}")]
            )
        else:
            # ЗВИЧАЙНИЙ РЕЖИМ
            icon = "⭐" if is_special else "💬"
            # Клік відкриває меню дій
            buttons.append([InlineKeyboardButton(f"{icon} {title}", callback_data=f"select_chat:{c_id}:{p_id}:{page}")])

    # 2. Навігація (<- Стор ->)
    nav = []
    if page > 1:
        nav.append(InlineKeyboardButton("⬅️", callback_data=f"page:{p_id}:{page-1}"))
    nav.append(InlineKeyboardButton(f"📄 {page}", callback_data="noop"))
    if (page * 10 < total_count):
        nav.append(InlineKeyboardButton("➡️", callback_data=f"page:{p_id}:{page+1}"))
    if nav:
        buttons.append(nav)

    # 3. Нижні кнопки керування
    if select_mode:
        # В режимі вибору: Видалити або Скасувати
        count = len(selected_ids)
        buttons.append(
            [
                InlineKeyboardButton(
                    f"🗑 Видалити вибрані ({count})",
                    callback_data=f"chat:mode:delete_selected:{p_id}:{page}",
                )
            ]
        )
        buttons.append([InlineKeyboardButton("🔙 Скасувати вибір", callback_data=f"chat:mode:cancel:{p_id}:{page}")])
    else:
        # Звичайний режим: Додати, Вибрати, Закрити
        buttons.append([InlineKeyboardButton("➕ Додати групу", callback_data=f"proj:add_chat_input:{p_id}")])
        buttons.append([InlineKeyboardButton("✅ Вибрати декілька", callback_data=f"chat:mode:select:{p_id}:{page}")])
        buttons.append([InlineKeyboardButton("❌ Закрити список", callback_data="close_list")])

    return InlineKeyboardMarkup(buttons)

def chat_actions_kb(c_id, link, p_id, page, is_special=False, timer=None):
    """Меню дій з групою: Таймер + Спец.текст"""
    clean_link = link
    if not link.startswith("http"):
        clean_link = f"https://t.me/{link.replace('@', '')}"

    spec_status = "✅ Увімкнено" if is_special else "❌ Вимкнено"
    timer_str = f"{timer}с" if timer else "Стандарт"

    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🔗 Перейти в групу", url=clean_link)],
            [InlineKeyboardButton(f"📝 Спец. Текст ({spec_status})", callback_data=f"chat:set_spec:{c_id}:{p_id}:{page}")],
            [InlineKeyboardButton(f"⏱ Таймер ({timer_str})", callback_data=f"chat:set_timer:{c_id}:{p_id}:{page}")],
            [InlineKeyboardButton("🗑 Видалити з бази", callback_data=f"chat:del:{c_id}:{p_id}:{page}")],
            [InlineKeyboardButton("🔙 Назад до списку", callback_data=f"proj:chats:{p_id}:{page}")],
        ]
    )

def chat_settings_kb(chat_id, is_special):
    btns = [
        [InlineKeyboardButton("📝 Спец. Пост", callback_data=f"set_msg:{chat_id}")],
        [InlineKeyboardButton("⏱ Таймер", callback_data=f"set_timer:{chat_id}")],
    ]
    if is_special:
        btns.append([InlineKeyboardButton("🔙 Скинути", callback_data=f"reset_chat:{chat_id}")])

    btns.append([InlineKeyboardButton("🔙 Назад", callback_data="close_list")])
    return InlineKeyboardMarkup(btns)

def cancel_only_kb():
    return ReplyKeyboardMarkup([[KeyboardButton("❌ Скасувати")]], resize_keyboard=True)

def cancel_kb(payload=None):
    # Payload support for cancelling specific flows if needed, current simple version
    return ReplyKeyboardMarkup([[KeyboardButton("❌ Скасувати")]], resize_keyboard=True)

cancel_btn = ReplyKeyboardMarkup([[KeyboardButton("❌ Скасувати")]], resize_keyboard=True)

def method_menu():
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton("📱 Вхід через Код (SMS)"), KeyboardButton("📸 Вхід через QR-код")],
            [KeyboardButton("❌ Скасувати")],
        ],
        resize_keyboard=True,
    )

def qr_check_menu():
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton("✅ Я просканував QR"), KeyboardButton("🔄 Оновити QR")],
            [KeyboardButton("❌ Скасувати")],
        ],
        resize_keyboard=True,
    )

auth_btn = ReplyKeyboardMarkup([[KeyboardButton("🔓 Авторизуватися")]], resize_keyboard=True, one_time_keyboard=True)


async def run_leads_monitor_loop(user_id):
    """
    Фоновий цикл: перевіряє вхідні повідомлення на всіх воркерах
    і пересилає їх адміну.
    """
    print("👀 Leads Monitor Started")
    while True:
        try:
            accounts = db.get_active_accounts(user_id)
            if not accounts:
                await asyncio.sleep(30)
                continue

            for acc in accounts:
                phone = acc[0]
                status = acc[2]

                if status in ["dead", "floodwait"]:
                    continue

                asyncio.create_task(check_and_forward_messages(user_id, phone))
                await asyncio.sleep(2)

            await asyncio.sleep(30)

        except Exception as e:
            print(f"Leads Monitor Error: {e}")
            await asyncio.sleep(10)

 # --- ЛОГІКА СТАРТУ ---
@admin_app.on_message(filters.command("start") & ~filters.me)
async def start_cmd(client, message):
    if not getattr(message, "from_user", None):
        return
    user_id = int(message.from_user.id)
    username = getattr(message.from_user, "username", None)
    ensure_user_record(user_id, username=username)

    ok, reason = ensure_user_access(user_id, username=username)
    if not ok:
        auth_states[user_id] = {"step": "WAIT_INVITE_CODE"}
        await message.reply(
            f"{reason}\n\nНадішліть інвайт-код одним повідомленням.",
        )
        return
    db.add_user(
        user_id,
        username,
        role=("owner" if is_owner(user_id) else ("admin" if is_admin(user_id) else "user")),
        status="active",
    )

    # Скидаємо стани
    if user_id in auth_states:
        del auth_states[user_id]

    # 🔥 ЗАПУСК ПРИБИРАЛЬНИКА (Фоново)
    asyncio.create_task(run_garbage_collector(user_id))

    # 🔥 ЗАПУСК МОНІТОРИНГУ ЛІДІВ (Фоново)
    t = leads_monitor_tasks.get(user_id)
    if not t or t.done():
        leads_monitor_tasks[user_id] = asyncio.create_task(run_leads_monitor_loop(user_id))

    kb = ReplyKeyboardMarkup(
        [[KeyboardButton("📢 Робота з Групами")], [KeyboardButton("👤 Робота з ПП (ЛС)")]],
        resize_keyboard=True,
    )

    await message.reply(
        "👋 **Express Manager v2.0**\nОбери глобальний режим роботи внизу 👇",
        reply_markup=kb,
    )


@admin_app.on_message(filters.command("logid") & ~filters.me)
async def logid_cmd(client, message: Message):
    if not getattr(message, "from_user", None):
        return
    if not is_owner(message.from_user.id):
        return

    src_msg = message.reply_to_message or message

    chat_obj = None
    if getattr(src_msg, "forward_from_chat", None):
        chat_obj = src_msg.forward_from_chat
    elif getattr(src_msg, "sender_chat", None):
        chat_obj = src_msg.sender_chat

    if not chat_obj:
        await admin_app.send_message(message.chat.id, "Перешли сюди пост з каналу і відповідай на нього командою /logid")
        return

    await admin_app.send_message(message.chat.id, f"chat_id: `{chat_obj.id}`")


@admin_app.on_message(filters.command("testlog") & ~filters.me)
async def testlog_cmd(client, message: Message):
    if not getattr(message, "from_user", None):
        return
    if not is_owner(message.from_user.id):
        return

    try:
        ok = await ensure_log_channel_ready()
        if not ok:
            await admin_app.send_message(message.chat.id, "LOG_CHANNEL_ID недоступний. Створи приватну групу для логів і додай туди бота, потім отримай chat_id через /logid.")
            return

        await admin_app.send_message(get_log_target(), "✅ testlog: бот може писати сюди")
        await admin_app.send_message(message.chat.id, "OK: testlog відправлено")
    except Exception as e:
        await admin_app.send_message(message.chat.id, f"Помилка testlog: `{str(e)[:200]}`")


@admin_app.on_message(filters.command("diag") & ~filters.me)
async def diag_cmd(client, message: Message):
    if not getattr(message, "from_user", None):
        return
    if not is_owner(message.from_user.id):
        return

    try:
        now = int(time.time())
        folders = db.cursor.execute(
            "SELECT id, name, content_text, content_photo, forward_ref FROM folders ORDER BY id DESC LIMIT 20"
        ).fetchall()

        lines = ["🩺 **DIAG**"]
        for f in folders:
            p_id, name, content_text, content_photo, forward_ref = f
            has_content = bool(content_text or content_photo or forward_ref)

            chats_total = db.cursor.execute(
                "SELECT COUNT(*) FROM folder_chats WHERE folder_id = ?",
                (p_id,),
            ).fetchone()[0]
            chats_due = db.cursor.execute(
                "SELECT COUNT(*) FROM folder_chats WHERE folder_id = ? AND COALESCE(next_run_time, 0) <= ?",
                (p_id, now),
            ).fetchone()[0]
            next_due = db.cursor.execute(
                "SELECT MIN(COALESCE(next_run_time, 0)) FROM folder_chats WHERE folder_id = ?",
                (p_id,),
            ).fetchone()[0]

            workers_cnt = 0
            try:
                workers_cnt = len(db.get_folder_accounts(p_id) or [])
            except Exception:
                workers_cnt = 0

            task = project_tasks.get(p_id)
            running = bool(task and not task.done())

            next_in = None
            if next_due is not None:
                try:
                    next_in = int(next_due) - now
                except Exception:
                    next_in = None

            lines.append(
                f"\n📁 P{p_id} `{name}`\n"
                f"- Content: {'✅' if has_content else '❌'}\n"
                f"- Workers: `{workers_cnt}`\n"
                f"- Chats: `{chats_total}` | due: `{chats_due}`\n"
                f"- Running: {'🟢' if running else '⚪️'}\n"
                f"- Next in: `{next_in}`s"
            )

        ok_log = await ensure_log_channel_ready()
        lines.append(f"\n\n📣 Log target: `{get_log_target()}` -> {'✅' if ok_log else '❌'}")
        lines.append(
            "\n\n⚙️ Scheduler:"
            f"\n- Queue: `{monitor_state.get('stats', {}).get('queue_size', 0)}`"
            f"\n- Due: `{monitor_state.get('stats', {}).get('due_chats', 0)}`"
            f"\n- Skip-own: `{monitor_state.get('stats', {}).get('skipped_own_last_msg', 0)}`"
            f"\n- Welcome detected: `{monitor_state.get('stats', {}).get('welcome_detected', 0)}`"
            f"\n- Welcome clicked: `{monitor_state.get('stats', {}).get('welcome_clicked', 0)}`"
            f"\n- Welcome unverified: `{monitor_state.get('stats', {}).get('welcome_unverified', 0)}`"
            f"\n- Welcome click_failed: `{monitor_state.get('stats', {}).get('welcome_click_failed', 0)}`"
        )
        if monitor_state.get("worker_limits"):
            lines.append("\n👷 Worker limits:")
            for ph, lim in list(monitor_state.get("worker_limits", {}).items())[:12]:
                lines.append(
                    f"- `{ph}` H `{lim.get('hour_left', 0)}/{lim.get('hour_cap', 0)}`"
                    f" | D `{lim.get('daily_left', 0)}/{lim.get('daily_cap', 0)}`"
                    f" | R `{lim.get('risk_count', 0)}`"
                )

        lines.append(
            "\n📩 PM relay:"
            f"\n- ok: `{pm_relay_stats.get('ok', 0)}`"
            f"\n- fallback_dm: `{pm_relay_stats.get('fallback_dm', 0)}`"
            f"\n- drop_no_target: `{pm_relay_stats.get('drop_no_target', 0)}`"
        )

        engine_rows = db.list_user_engine_states(int(message.from_user.id), engine_kind="group")
        if engine_rows:
            lines.append("\n♻️ Engine runtime state:")
            for project_id, desired_running, runtime_status, last_heartbeat, last_started_at, last_stopped_at, last_exit_reason, last_error, run_token in engine_rows[:40]:
                lines.append(
                    f"- P{project_id}: desired `{desired_running}` | status `{runtime_status}`"
                    f" | hb `{last_heartbeat}` | stop_reason `{last_exit_reason or '-'}'"
                    f" | err `{(last_error or '-')[:80]}`"
                )

        await admin_app.send_message(message.chat.id, "\n".join(lines), disable_web_page_preview=True)
    except Exception as e:
        await admin_app.send_message(message.chat.id, f"diag error: `{str(e)[:200]}`")


@admin_app.on_message(filters.command("invite_create") & ~filters.me)
async def invite_create_cmd(client, message: Message):
    if not getattr(message, "from_user", None) or not is_owner(message.from_user.id):
        return
    parts = (message.text or "").split()
    custom = parts[1].strip() if len(parts) > 1 else None
    code = custom or f"INV-{os.urandom(4).hex().upper()}"
    expires_at = int(time.time()) + 7 * 86400
    try:
        db.create_invite(message.from_user.id, code, expires_at=expires_at, uses_limit=1)
        await message.reply(f"✅ Інвайт створено: `{code}`\nДійсний до: `{expires_at}`")
    except Exception as e:
        await message.reply(f"❌ Не вдалося створити код: `{str(e)[:180]}`")


@admin_app.on_message(filters.command("invite_list") & ~filters.me)
async def invite_list_cmd(client, message: Message):
    if not getattr(message, "from_user", None) or not is_owner(message.from_user.id):
        return
    rows = db.list_invites()[:20]
    if not rows:
        await message.reply("Інвайтів немає.")
        return
    lines = ["🎟 **Останні інвайти**"]
    for code, created_by, created_at, expires_at, uses_limit, uses_count, revoked, used_by, used_at in rows:
        lines.append(
            f"`{code}` | uses `{uses_count}/{uses_limit}` | revoked `{revoked}` | used_by `{used_by}`"
        )
    await message.reply("\n".join(lines))


@admin_app.on_message(filters.command("invite_revoke") & ~filters.me)
async def invite_revoke_cmd(client, message: Message):
    if not getattr(message, "from_user", None) or not is_owner(message.from_user.id):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await message.reply("Використання: `/invite_revoke CODE`")
        return
    db.revoke_invite(parts[1].strip())
    await message.reply("✅ Інвайт відкликано.")


@admin_app.on_message(filters.command("users") & ~filters.me)
async def users_cmd(client, message: Message):
    if not getattr(message, "from_user", None) or not is_owner(message.from_user.id):
        return
    rows = db.list_users()[:50]
    if not rows:
        await message.reply("Користувачів поки немає.")
        return
    lines = ["👥 **Users**"]
    for user_id, username, role, status, joined_at, access_granted_at in rows:
        lines.append(f"`{user_id}` @{username or '-'} | `{role}` | `{status}`")
    await message.reply("\n".join(lines))


@admin_app.on_message(filters.command("block_user") & ~filters.me)
async def block_user_cmd(client, message: Message):
    if not getattr(message, "from_user", None) or not is_owner(message.from_user.id):
        return
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].lstrip("-").isdigit():
        await message.reply("Використання: `/block_user USER_ID`")
        return
    target = int(parts[1])
    db.set_user_status(target, "blocked")
    await message.reply(f"✅ User `{target}` заблоковано.")


@admin_app.on_message(filters.command("unblock_user") & ~filters.me)
async def unblock_user_cmd(client, message: Message):
    if not getattr(message, "from_user", None) or not is_owner(message.from_user.id):
        return
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].lstrip("-").isdigit():
        await message.reply("Використання: `/unblock_user USER_ID`")
        return
    target = int(parts[1])
    db.set_user_status(target, "active")
    await message.reply(f"✅ User `{target}` розблоковано.")


@admin_app.on_message(filters.command("unlock_worker") & ~filters.me)
async def unlock_worker_cmd(client, message: Message):
    if not getattr(message, "from_user", None) or not is_owner(message.from_user.id):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await message.reply("Використання: `/unlock_worker <phone|account_id>`")
        return
    target = parts[1].strip()
    if target.isdigit():
        released = db.force_release_account_lock(account_id=int(target))
    else:
        released = db.force_release_account_lock(phone=target)
    await message.reply(f"✅ Знято lock-ів: `{released}`")

# --- РЕЄСТРАЦІЯ ---
@admin_app.on_message(filters.regex("🔓 Авторизуватися"))
async def register_user(client: Client, message: Message):
    if not getattr(message, "from_user", None):
        return
    if not await ensure_user_access_message(message):
        return
    user_id = message.from_user.id
    await safe_delete(message) # Видаляємо кнопку юзера
    
    db.add_user(user_id, message.from_user.username)
    cleanup_state(user_id)
    auth_states[user_id]["step"] = "SELECT_METHOD"
    
    await refresh_interface(
        user_id,
        "✅ **Профіль створено!**\n👇 **Обери метод входу:**", 
        method_menu()
    )

 # --- ГОЛОВНИЙ ОБРОБНИК (КНОПКИ) ---
@admin_app.on_message(filters.text & ~filters.command("start") & ~filters.regex("🔓") & ~filters.me)
async def handle_process(client: Client, message: Message):
    if not getattr(message, "from_user", None):
        return
    user_id = int(message.from_user.id)
    pre_state = auth_states.get(user_id, {})
    if not await ensure_access_or_request_invite(message, pre_state):
        return
    user_id = message.from_user.id
    text = message.text

    if isinstance(text, str) and text.startswith("/"):
        return

    # ІГНОРУВАННЯ КНОПКИ-ЛЕГЕНДИ
    if text.startswith("🟢 Актив |"):
        await safe_delete(message)
        return

    # --- 1. CLEAN CHAT: Видаляємо повідомлення юзера одразу ---
    # NOTE: Moved this logic to input_handler for text inputs, but kept here for buttons
    # However, if input_handler catches *all* text not caught by filters, we might have overlap/conflict.
    # The user request provided a separate input_handler for text input states.
    # We should merge or ensure priority.
    # This handler catches specific button text. 
    # If a button is pressed, it matches exact strings.
    # If free text is entered, it might fall through if not handled here.
    
    # If text is a known button command, handle it and return.
    # If it is NOT a button command, continue propagation to input_handler?
    # Or handle everything here?
    # The user provided input_handler separately.
    # Let's check known buttons first.
    
    text_low = (text or "").lower() if isinstance(text, str) else ""

    known_buttons = [
        "📁 Мої Проєкти", "📂 Мої Акаунти", "➕ Додати акаунт", "📊 Статистика",
        "➕ Створити проєкт", "🔙 Назад", "🔙 До проєктів", 
        "🔙 Назад до списку",
        "📢 Робота з Групами", "👤 Робота з ПП (ЛС)",
        "🔍 Пошук", "📝 Текст розсилки", "📋 Статистика ЛС",
        "📢 Перейти до Груп",
        "🛡 Admin Panel",
        "📱 Вхід через Код (SMS)", "📸 Вхід через QR-код", "❌ Скасувати",
        "✅ Я просканував QR", "🔄 Оновити QR"
    ]
    is_nav_button = (
        text in known_buttons
        or text.startswith("📂 ")
        or " розсилки P" in text
        or " Воркери P" in text
        or "Toggle " in text
        or "🔙 Назад до P" in text
        or "📋 Список груп P" in text
        or "🔎 Пошук груп для P" in text
        or "🚀 Запустити вступ P" in text
        or "🚀 Запустити розсилку P" in text
        or "🔧 " in text
        or "⚙️ " in text
        or "проксі" in text_low
        or "перевірити проксі" in text_low
        or "Stealth" in text
        or "Перевірити спам" in text
        or "Видалити" in text
    )

    if is_nav_button:
        await safe_delete(message)
        
        # Ініціалізація
        if user_id not in auth_states:
            auth_states[user_id] = {"interface_id": None}

        if text in ["📢 Робота з Групами", "👤 Робота з ПП (ЛС)"]:
            mode = "group" if text == "📢 Робота з Групами" else "pm"
            auth_states.setdefault(user_id, {})["global_mode"] = mode
            mode_text = "Груп 📢" if mode == "group" else "Особистих Повідомлень (ЛС) 👤"

            await refresh_interface(
                user_id,
                f"✅ **Режим встановлено:** Розсилка для {mode_text}\n\nВикористовуй меню нижче 👇\n_(Щоб змінити режим, напиши /start)_",
                main_menu_kb(user_id),
            )
            return

        if text == "📢 Перейти до Груп":
            mode = "group"
            auth_states.setdefault(user_id, {})["global_mode"] = mode
            await refresh_interface(user_id, "Головне меню", main_menu_kb(user_id))
            return

        if text == "🛡 Admin Panel":
            if not is_owner(user_id):
                await refresh_interface(user_id, "⛔ Доступ заборонено.", main_menu_kb(user_id))
                return
            auth_states.setdefault(user_id, {})["step"] = None
            await refresh_interface(
                user_id,
                "🛡 **Admin Panel**\n\nОбери дію для керування доступом і сервісом.",
                owner_admin_panel_kb(),
            )
            return

        # === ГОЛОВНЕ МЕНЮ ===
        if text == "📁 Мої Проєкти":
            mode = auth_states.get(user_id, {}).get("global_mode", "group")
            projects = db.cursor.execute(
                "SELECT id, name FROM folders WHERE user_id=? AND COALESCE(project_type, 'group')=?",
                (user_id, mode),
            ).fetchall()

            mode_name = "Груп" if mode == "group" else "ЛС"

            if not projects:
                await refresh_interface(
                    user_id,
                    f"🤷‍♂️ У тебе ще немає проєктів для {mode_name}.",
                    ReplyKeyboardMarkup(
                        [[KeyboardButton("➕ Створити проєкт"), KeyboardButton("🔙 Назад")]],
                        resize_keyboard=True,
                    ),
                )
            else:
                await refresh_interface(user_id, f"📂 Твої проєкти ({mode_name}):", projects_list_kb(projects))
            return

        if text == "📊 Статистика":
            stats = db.get_stats(user_id)
            active_accs = len(db.get_active_accounts(user_id))
            
            projects = db.get_user_folders(user_id)
            groups_reached = 0
            for p in projects:
                cnt = db.cursor.execute("SELECT COUNT(*) FROM folder_chats WHERE folder_id = ? AND next_run_time > 0", (p[0],)).fetchone()[0]
                groups_reached += cnt

            report = (
                f"📊 **Твоя Статистика:**\n\n"
                f"📨 **Успішно надіслано:** {stats[0]}\n"
                f"🤝 **Лідів:** {stats[1]}\n"
                f"📢 **Охоплення груп:** {groups_reached}\n"
                f"🤖 **Воркери:** {active_accs}"
            )
            await refresh_interface(user_id, report, main_menu_kb(user_id))
            return

        if text == "📋 Статистика ЛС":
            try:
                bl = db.get_pm_blacklist_count()
            except Exception:
                bl = 0

            report = (
                "📋 **Статистика ЛС**\n\n"
                f"✅ В чорному списку (вже написали): **{bl}**"
            )
            await refresh_interface(user_id, report, main_menu_kb(user_id))
            return

        if text == "🔍 Пошук":
            await safe_delete(message)

            kb = InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton("📡 Відкрити Live-меню @PriceNFTbot", callback_data="pm:live_start")],
                    [InlineKeyboardButton("🚀 ЗАПУСТИТИ РОЗСИЛКУ", callback_data="pm:run_engine")],
                ]
            )

            await refresh_interface(
                user_id,
                "⚙️ **Пошук Лідів (Live-Дзеркало)**\n\n"
                "Бот підключиться до PriceNFTbot і буде транслювати його меню сюди. Ти зможеш сам проклікати потрібні моделі і натиснути «Найти»!",
                kb,
            )
            return

        if text == "📝 Текст розсилки":
            await safe_delete(message)
            auth_states[user_id]["step"] = "WAIT_PM_GLOBAL_TEXT"

            row = db.cursor.execute(
                "SELECT content_text FROM global_pm_settings WHERE user_id=?",
                (user_id,),
            ).fetchone()
            curr_text = row[0] if row and row[0] else "Немає"

            await refresh_interface(
                user_id,
                f"✍️ **Поточний текст для ЛС:**\n\n{curr_text}\n\n"
                "Відправ нове повідомлення (з фото або без), щоб оновити текст.\n"
                "_(Ти можеш використовувати тег {name}, щоб бот підставляв ім'я)_",
                cancel_only_kb(),
            )
            return

        if text == "➕ Додати акаунт":
            auth_states[user_id]["step"] = "SELECT_METHOD"
            await refresh_interface(user_id, "🔑 **Обери метод:**", method_menu())
            return

        if text == "📂 Мої Акаунти":
            await safe_delete(message)

            accounts = db.get_active_accounts(user_id)
            if not accounts:
                await admin_app.send_message(user_id, "🤷‍♂️ Список пустий.", reply_markup=main_menu_kb(user_id))
                return

            msg_text = "🤖 **Керування Воркерами**\n\n🟢 Основа | 🟠 Резерв | 🟡 Flood | 💀 Мертвий\n🌍 — Підключено проксі"
            btns = []
            now = int(time.time())

            acc_data = db.cursor.execute(
                "SELECT phone, username, status, next_action_time, name, role, proxy_ip FROM accounts WHERE user_id=?",
                (user_id,),
            ).fetchall()

            for acc in acc_data:
                phone, username, status, next_action, name, role, proxy_ip = acc

                icon = "🟢"
                if status == "dead":
                    icon = "💀"
                elif status == "floodwait" and (next_action or 0) > now:
                    icon = "🟡"
                elif role == "reserve":
                    icon = "🟠"

                proxy_icon = "🌍" if proxy_ip else ""
                display_name = name if name else (username or phone)
                label = f"{icon} {display_name} | {phone} {proxy_icon}".strip()
                btns.append([InlineKeyboardButton(label, callback_data=f"acc:manage:{phone}")])

            btns.append([InlineKeyboardButton("❌ Закрити список", callback_data="close_list")])
            await admin_app.send_message(user_id, msg_text, reply_markup=InlineKeyboardMarkup(btns))
            return

        if text == "➕ Створити проєкт":
            mode = auth_states.get(user_id, {}).get("global_mode", "group")
            auth_states[user_id]["step"] = "WAIT_PROJECT_NAME"
            auth_states[user_id]["draft_type"] = mode

            type_name = "Груп" if mode == "group" else "ЛС"
            await refresh_interface(
                user_id,
                f"✍️ Введи назву нового проєкту для розсилки ({type_name}):",
                cancel_only_kb(),
            )
            return

        if text == "🔙 Назад" or text == "🔙 До проєктів" or text == "❌ Скасувати":
            cleanup_state(user_id)
            await refresh_interface(user_id, "Головне меню", main_menu_kb(user_id))
            return

        # === ВІДКРИТТЯ ПРОЄКТУ ===
        if text.startswith("📂 "):
            p_name = text.replace("📂 ", "")
            projects = db.get_user_folders(user_id)
            p_id = next((p[0] for p in projects if p[1] == p_name), None)
            if p_id:
                await open_project_view(user_id, p_id)
            return

        # === НАЗАД (ВИХІД З ПРОЄКТУ) ===
        if text == "🔙 Назад до списку":
            state = auth_states.get(user_id, {})
            if state.get("interface_id"):
                try:
                    await client.delete_messages(user_id, state["interface_id"])
                except Exception:
                    pass
            if state.get("nav_msg_id"):
                try:
                    await client.delete_messages(user_id, state["nav_msg_id"])
                except Exception:
                    pass
            cleanup_state(user_id)
            await refresh_interface(user_id, "📂 **Список проєктів:**", projects_list_kb(db.get_user_folders(user_id)))
            return

        # === НАЛАШТУВАННЯ ПРОЄКТУ ===
        if "📝 Текст розсилки P" in text:
            p_id = int(text.split("P")[-1].strip())
            if not ensure_project_access(user_id, p_id):
                return
            auth_states[user_id] = {"step": "WAIT_PROJECT_TEXT", "project_id": p_id}
            await refresh_interface(user_id, "✍️ Введи текст оголошення:", cancel_only_kb())
            return

        if "🖼 Фото розсилки P" in text:
            p_id = int(text.split("P")[-1].strip())
            if not ensure_project_access(user_id, p_id):
                return
            auth_states[user_id] = {"step": "WAIT_PROJECT_PHOTO", "project_id": p_id}
            await refresh_interface(user_id, "🖼 Надішли фото одним файлом:", cancel_only_kb())
            return

        if "📝 Контент розсилки P" in text:
            p_id = int(text.split("P")[-1].strip())
            if not ensure_project_access(user_id, p_id):
                return
            auth_states[user_id] = {"step": "WAIT_COPY_CONTENT", "project_id": p_id}
            await refresh_interface(user_id, "📥 **Перешли пост**, який треба розсилати:", cancel_only_kb())
            return

        if "👥 Воркери P" in text:
            p_id = int(text.split("P")[-1].strip())
            if not ensure_project_access(user_id, p_id):
                return
            all_accounts = db.get_active_accounts(user_id)
            folder_accounts = [acc[0] for acc in db.get_folder_accounts(p_id)]
            
            btns = []
            for acc in all_accounts:
                status = "✅" if acc[0] in folder_accounts else "❌"
                btns.append([KeyboardButton(f"Toggle {acc[0]} for P{p_id} {status}")])
            btns.append([KeyboardButton(f"🔙 Назад до P{p_id}")])
            
            await refresh_interface(user_id, "Прив'язка воркерів:", ReplyKeyboardMarkup(btns, resize_keyboard=True))
            return

        if text.startswith("Toggle "):
            parts = text.split(" ")
            phone = parts[1]
            p_id = int(parts[3].replace("P", ""))
            if not ensure_project_access(user_id, p_id):
                return
            if not ensure_account_access(user_id, phone):
                return
            
            folder_accounts = [acc[0] for acc in db.get_folder_accounts(p_id)]
            if phone in folder_accounts:
                db.unbind_account_from_folder(p_id, phone, user_id=user_id)
                await admin_app.send_message(user_id, f"➖ Акаунт {phone} відкріплено.")
            else:
                db.bind_account_to_folder(p_id, phone, user_id=user_id)
                await admin_app.send_message(user_id, f"➕ Акаунт {phone} додано.")
            
            return

        if text.startswith("🔙 Назад до P"):
            p_id = int(text.split("P")[-1].strip())
            if not ensure_project_access(user_id, p_id):
                return
            await open_project_view(user_id, p_id)
            return

        if text.startswith("📋 Список груп P"):
            p_id = int(text.split("P")[-1].strip())
            if not ensure_project_access(user_id, p_id):
                return
            total = db.count_chats(p_id, user_id=user_id)
            if total == 0:
                await refresh_interface(user_id, "Груп немає.", project_card_kb(p_id))
            else:
                chats = db.get_chats_page(p_id, 1, user_id=user_id)
                await refresh_interface(user_id, f"📋 **Список груп (P{p_id}):** {total}", chats_page_kb(p_id, 1, chats, total))
            return

        if text.startswith("🔎 Пошук груп для P"):
            p_id = int(text.split("P")[-1].strip())
            if not ensure_project_access(user_id, p_id):
                return
            cur_state = auth_states.get(user_id, {})
            auth_states[user_id] = {
                "step": "WAIT_SEARCH_QUERY",
                "payload": p_id,
                "interface_id": cur_state.get("interface_id"),
            }
            await refresh_interface(user_id, "🔎 Що шукаємо?", cancel_only_kb())
            return

        if "🚀 Запустити вступ P" in text:
            p_id = int(text.split("P")[-1].strip())
            if not ensure_project_access(user_id, p_id):
                return

            all_chats = db.cursor.execute(
                "SELECT title, link FROM folder_chats WHERE folder_id = ?",
                (p_id,),
            ).fetchall()

            if not all_chats:
                await admin_app.send_message(user_id, "❌ У цьому проєкті немає груп для вступу.")
                return

            queue_to_join = []
            for title, link in all_chats:
                queue_to_join.append((title, link))

            total = len(queue_to_join)

            status_msg = await admin_app.send_message(
                user_id,
                f"🚀 **Примусовий запуск вступу**\n"
                f"📂 Груп у базі: {total}\n"
                f"⏳ Ініціалізація воркерів...",
            )

            asyncio.create_task(
                run_mass_joiner(user_id, p_id, queue_to_join, status_msg, f"🚀 **Примусовий вступ P{p_id}**")
            )
            return

        if text.startswith("🚀 Запустити розсилку P"):
            p_id = int(text.split("P")[-1].strip())
            if not ensure_project_access(user_id, p_id):
                return
            asyncio.create_task(run_targeted_engine(user_id, p_id))
            await refresh_interface(user_id, f"🚀 Smart Engine P{p_id} запущено!", project_card_kb(p_id))
            return

        # === АКАУНТИ (ВИБІР І ДІЇ) ===
        state = auth_states[user_id]
        step = state.get("step")

        if step == "SELECT_ACCOUNT_FROM_LIST":
            if text == "🔙 Назад":
                cleanup_state(user_id)
                await refresh_interface(user_id, "Головне меню", main_menu_kb(user_id))
                return
            
            if " | " in text:
                selected_phone = text.split(" | ")[-1].strip()
                if not ensure_account_access(user_id, selected_phone):
                    return
                state["selected_phone"] = selected_phone
                state["step"] = "ACCOUNT_CONTROL_PANEL"
                await refresh_interface(user_id, f"🤖 **Керування:** `{selected_phone}`", account_control_kb(selected_phone))
                return

        if step == "ACCOUNT_CONTROL_PANEL":
            phone = state.get("selected_phone")

            # 1. ПЕРЕВІРКА ПРОКСІ (має йти першою!)
            if text.startswith("♻️ Перевірити проксі"):
                await safe_delete(message)
                status_msg = await admin_app.send_message(
                    user_id,
                    "🔄 **Підключаюсь до проксі...**\nЦе може зайняти до 10 секунд.",
                )

                row = db.cursor.execute(
                    "SELECT proxy_type, proxy_ip, proxy_port, proxy_user, proxy_pass FROM accounts WHERE phone=? AND user_id=?",
                    (phone, user_id),
                ).fetchone()

                if not row or not row[1]:
                    await status_msg.edit(f"⚠️ У акаунта {phone} не налаштовано проксі.")
                    return

                proxy_data = {
                    "type": row[0],
                    "ip": row[1],
                    "port": row[2],
                    "user": row[3],
                    "pass": row[4],
                }

                try:
                    success, result = await asyncio.to_thread(check_proxy_live, proxy_data)
                    if success:
                        await status_msg.edit(
                            f"✅ **Проксі працює ідеально!**\n\n"
                            f"🌍 IP: `{result}`\n"
                            f"⚙️ Тип: `{row[0]}`\n"
                            f"🛡 Тунель до Telegram відкрито."
                        )
                    else:
                        await status_msg.edit(
                            f"❌ **Проксі не відповідає!**\n\n"
                            f"Помилка з'єднання: `{result}`\n\n"
                            f"⚠️ Спробуйте інший проксі або перевірте пароль."
                        )
                except Exception as e:
                    await status_msg.edit(f"❌ Критична помилка тесту: {e}")
                return

            # 2. ВВІД НОВОГО ПРОКСІ
            elif text.startswith("🌐 Проксі"):
                auth_states[user_id]["step"] = "WAIT_PROXY_DATA"
                auth_states[user_id]["phone"] = phone
                await safe_delete(message)
                await refresh_interface(
                    user_id,
                    (
                        f"🌐 **Налаштування Проксі для {phone}**\n\n"
                        "Надішли проксі у форматі:\n"
                        "🔹 `ip:port:user:pass`\n"
                        "🔹 `http://ip:port:user:pass`\n\n"
                        "Напиши `OFF`, щоб вимкнути проксі."
                    ),
                    cancel_only_kb(),
                )
                return

            # 3. ВИДАЛИТИ
            elif text.startswith("🗑 Видалити"):
                db.soft_delete_account(user_id, phone)
                cleanup_state(user_id)
                await refresh_interface(user_id, "🗑 Акаунт видалено.", main_menu_kb(user_id))
                return

            # 4. СПАМБЛОК
            elif text.startswith("🏥 Перевірити спам"):
                await check_spamblock(client, None, user_id, phone)
                return

        # === АВТОРИЗАЦІЯ ===
        if step == "SELECT_METHOD":
            if text == "❌ Скасувати":
                cleanup_state(user_id)
                await refresh_interface(user_id, "Скасовано.", main_menu_kb(user_id))
                return
            if text == "📱 Вхід через Код (SMS)":
                state["step"] = "WAIT_PHONE"
                await refresh_interface(user_id, "📱 Введи номер:", cancel_only_kb())
                return
            if text == "📸 Вхід через QR-код":
                state["step"] = "WAIT_QR_SCAN"
                await start_qr_login_inline(client, None, user_id, state)
                return
                
        if step == "WAIT_QR_SCAN":
           if text == "✅ Я просканував QR":
               worker = state.get("client")
               try:
                   token_data = await worker.invoke(ExportLoginToken(api_id=TDESKTOP_API_ID, api_hash=TDESKTOP_API_HASH, except_ids=[]))
                   if isinstance(token_data, LoginTokenSuccess): await finalize_login_inline(user_id, worker)
                   else: await refresh_interface(user_id, "⏳ Ще не готово. Скануй ще раз.", qr_check_menu())
               except SessionPasswordNeeded:
                   state["step"] = "WAIT_PASS"; await refresh_interface(user_id, "🔐 Пароль (2FA):", cancel_kb("auth:start"))
               except Exception as e:
                    await refresh_interface(user_id, f"⚠️ Помилка: {e}", qr_check_menu())
           elif text == "🔄 Оновити QR": await start_qr_login_inline(client, message, user_id, state)
           elif text == "❌ Скасувати": cleanup_state(user_id); await refresh_interface(user_id, "Меню", main_menu_kb(user_id))
           return

    else:
        # Not a known button, pass to input_handler
        await message.continue_propagation()
        return


 # --- ОБРОБКА ВВОДУ (КОНТЕНТ) ---
@admin_app.on_message((filters.text | filters.photo) & ~filters.command("start") & ~filters.me)
async def unified_input_handler(client, message: Message):
    if not getattr(message, "from_user", None):
        return
    user_id = int(message.from_user.id)
    pre_state = auth_states.get(user_id, {})
    if not await ensure_access_or_request_invite(message, pre_state):
        return
    text = message.text or message.caption or ""
    
    await asyncio.sleep(0.5)
    
    # Якщо бот перезавантажився і забув юзера - ініціалізуємо
    if user_id not in auth_states:
        auth_states[user_id] = {}

    state = auth_states[user_id]
    step = state.get("step")
    payload = state.get("payload")

    p_id = state.get("project_id") or payload
    c_id = state.get("target_chat_db_id")

    if p_id and isinstance(p_id, int) and step != "WAIT_INVITE_CODE" and not ensure_project_access(user_id, p_id):
        auth_states[user_id] = {}
        await message.reply("⛔ Доступ до проєкту заборонено.")
        return
    if c_id and isinstance(c_id, int) and step != "WAIT_INVITE_CODE" and not ensure_chat_access(user_id, c_id):
        auth_states[user_id] = {}
        await message.reply("⛔ Доступ до групи заборонено.")
        return

    if step == "WAIT_INVITE_CODE":
        code = (text or "").strip()
        if not code:
            await message.reply("Надішліть інвайт-код текстом.")
            return
        ok, msg = db.consume_invite(user_id, code)
        if not ok:
            await message.reply(f"❌ {msg}")
            return
        auth_states[user_id] = {}
        await message.reply("✅ Доступ активовано. Напишіть /start")
        return

    if step == "WAIT_OWNER_INVITE_DAYS":
        if not is_owner(user_id):
            auth_states[user_id] = {}
            await message.reply("⛔ Доступ заборонено.")
            return
        raw = (text or "").strip()
        if not raw.lstrip("-").isdigit():
            await message.reply("Введи число `0..30`.")
            return
        days = int(raw)
        if days < 0 or days > 30:
            await message.reply("Допустимо: `0..30` днів.")
            return
        expires_at = None if days == 0 else int(time.time()) + days * 86400
        code = f"INV-{os.urandom(4).hex().upper()}"
        try:
            db.create_invite(user_id, code, expires_at=expires_at, uses_limit=1)
        except Exception as e:
            await refresh_interface(user_id, f"❌ Не вдалося створити інвайт: `{str(e)[:180]}`", owner_panel_back_kb())
            return
        auth_states.setdefault(user_id, {})["step"] = None
        await refresh_interface(
            user_id,
            "✅ **Одноразовий інвайт створено**\n\n"
            f"Код: `{code}`\n"
            f"Строк дії (unix): `{expires_at if expires_at else '-'}`\n"
            "Використань: `1`",
            owner_admin_panel_kb(),
        )
        return

    if step == "WAIT_OWNER_INVITE_REVOKE_CODE":
        if not is_owner(user_id):
            auth_states[user_id] = {}
            await message.reply("⛔ Доступ заборонено.")
            return
        code = (text or "").strip()
        if not code:
            await message.reply("Надішли код інвайта.")
            return
        db.revoke_invite(code)
        auth_states.setdefault(user_id, {})["step"] = None
        await refresh_interface(user_id, f"✅ Інвайт `{code}` відкликано.", owner_admin_panel_kb())
        return

    if step == "WAIT_OWNER_BLOCK_USER":
        if not is_owner(user_id):
            auth_states[user_id] = {}
            await message.reply("⛔ Доступ заборонено.")
            return
        raw = (text or "").strip()
        if not raw.lstrip("-").isdigit():
            await message.reply("Надішли коректний `user_id`.")
            return
        target = int(raw)
        if is_owner(target):
            await message.reply("⚠️ Owner не можна блокувати.")
            return
        db.set_user_status(target, "blocked")
        auth_states.setdefault(user_id, {})["step"] = None
        await refresh_interface(user_id, f"✅ User `{target}` заблоковано.", owner_admin_panel_kb())
        return

    if step == "WAIT_OWNER_UNBLOCK_USER":
        if not is_owner(user_id):
            auth_states[user_id] = {}
            await message.reply("⛔ Доступ заборонено.")
            return
        raw = (text or "").strip()
        if not raw.lstrip("-").isdigit():
            await message.reply("Надішли коректний `user_id`.")
            return
        target = int(raw)
        db.set_user_status(target, "active")
        auth_states.setdefault(user_id, {})["step"] = None
        await refresh_interface(user_id, f"✅ User `{target}` розблоковано.", owner_admin_panel_kb())
        return

    if step == "WAIT_OWNER_UNLOCK_WORKER":
        if not is_owner(user_id):
            auth_states[user_id] = {}
            await message.reply("⛔ Доступ заборонено.")
            return
        target = (text or "").strip()
        if not target:
            await message.reply("Надішли `phone` або `account_id`.")
            return
        released = db.force_release_account_lock(account_id=int(target)) if target.isdigit() else db.force_release_account_lock(phone=target)
        auth_states.setdefault(user_id, {})["step"] = None
        await refresh_interface(user_id, f"✅ Знято lock-ів: `{released}`.", owner_admin_panel_kb())
        return

    if step == "WAIT_IMPORT_TXT_FILE":
        await message.reply("📎 Надішли `.txt` файл документом для імпорту.")
        return

    if step == "WAIT_CHAT_TIMER":
        await safe_delete(message)
        c_id = state.get("payload")
        try:
            seconds = int((text or "").strip())
            db.cursor.execute(
                """
                UPDATE folder_chats
                SET special_timer_seconds = ?, next_run_time = ?
                WHERE id = ?
                  AND folder_id IN (SELECT id FROM folders WHERE user_id=?)
                """,
                (seconds, int(time.time()), c_id, user_id),
            )
            db.commit_safe()

            auth_states[user_id].pop("step", None)
            target_p_id = state.get("target_p_id")
            target_page = state.get("target_page") or 1
            await show_chats_page(user_id, target_p_id, target_page, state.get("interface_id"), select_mode=False)
        except Exception:
            try:
                await admin_app.edit_message_text(
                    chat_id=user_id,
                    message_id=state.get("interface_id"),
                    text="❌ Помилка! Введи число.",
                    reply_markup=InlineKeyboardMarkup(
                        [[InlineKeyboardButton("🔙 Скасувати", callback_data=f"select_chat:{c_id}:{state.get('target_p_id')}:{state.get('target_page') or 1}")]]
                    ),
                )
            except Exception:
                pass
        return

    if step == "WAIT_PROXY_DATA":
        phone = state.get("phone")
        if phone and not ensure_account_access(user_id, phone):
            auth_states[user_id] = {}
            await message.reply("⛔ Доступ до акаунта заборонено.")
            return
        await safe_delete(message)

        if text.upper() == "OFF":
            db.set_proxy(phone, None, None, None, None, user_id=user_id)
            auth_states[user_id]["step"] = "ACCOUNT_CONTROL_PANEL"
            await refresh_interface(
                user_id,
                "❌ Проксі відключено. Акаунт працює напряму.",
                account_control_kb(phone),
            )
            return

        parsed = parse_proxy_string(text)
        if not parsed:
            await refresh_interface(
                user_id,
                "⚠️ **Невірний формат!**\nСпробуй: `ip:port:user:pass`",
                cancel_only_kb(),
            )
            return

        status_msg = await admin_app.send_message(
            user_id,
            "🔄 **Підключаюсь до проксі...**\nПеревіряю зовнішню IP...",
        )

        is_alive, result_ip = await asyncio.to_thread(check_proxy_live, parsed)

        if is_alive:
            db.set_proxy(
                phone,
                parsed["ip"],
                parsed["port"],
                parsed["user"],
                parsed["pass"],
                p_type=parsed.get("type") or "socks5",
                user_id=user_id,
            )

            auth_states[user_id]["step"] = "ACCOUNT_CONTROL_PANEL"
            await status_msg.delete()
            await refresh_interface(
                user_id,
                f"✅ **Проксі підключено успішно!**\n\n"
                f"🌍 **Нова IP:** `{result_ip}`\n"
                f"⚙️ **Хост:** `{parsed['ip']}`\n"
                f"🛡 **Тип:** `{parsed.get('type')}`",
                account_control_kb(phone),
            )
        else:
            await status_msg.edit(
                f"❌ **Проксі не працює!**\n\n"
                f"Помилка з'єднання: `{result_ip}`\n\n"
                f"⚠️ Дані НЕ збережено. Спробуйте інший проксі або перевірте логін/пароль."
            )
        return

    if step == "WAIT_CHAT_SPECIAL":
        await safe_delete(message)
        c_id = state.get("payload")
        content = (text or "").strip()

        if content.upper() == "OFF":
            db.cursor.execute(
                """
                UPDATE folder_chats
                SET is_special=0, special_text=NULL, next_run_time=?
                WHERE id=? AND folder_id IN (SELECT id FROM folders WHERE user_id=?)
                """,
                (int(time.time()), c_id, user_id),
            )
        else:
            db.cursor.execute(
                """
                UPDATE folder_chats
                SET is_special=1, special_text=?, next_run_time=?
                WHERE id=? AND folder_id IN (SELECT id FROM folders WHERE user_id=?)
                """,
                (content, int(time.time()), c_id, user_id),
            )
        db.commit_safe()

        auth_states[user_id].pop("step", None)
        target_p_id = state.get("target_p_id")
        target_page = state.get("target_page") or 1
        await show_chats_page(user_id, target_p_id, target_page, state.get("interface_id"), select_mode=False)

    current_proj = state.get("current_project_id")
    if current_proj and text and not step:
        t = text.strip()

        if "t.me/addlist/" in t:
            await safe_delete(message)
            status_msg = await admin_app.send_message(
                user_id,
                "📂 **Аналізую папку чатів...**\nЦе може зайняти кілька секунд.",
            )

            chats_from_folder = await scrape_chat_folder(user_id, t)
            if not chats_from_folder:
                await status_msg.edit("❌ Не вдалося витягнути чати.")
                return

            added_count = 0

            for title, link in chats_from_folder:
                if db.add_chat_to_folder(current_proj, title, link, 0):
                    added_count += 1

            report_text = (
                f"📂 **Аналіз папки завершено**\n"
                f"🔗 Всього лінків: {len(chats_from_folder)}\n"
                f"🆕 Нових у базі: {added_count}\n"
                f"⏸ Автовступ вимкнено.\n"
                f"Запусти вступ вручну кнопкою `🚀 Запустити вступ`."
            )
            await status_msg.edit(report_text)

            return

        elif ("t.me/" in t) or t.startswith("@"): 
            await safe_delete(message)

            link = t
            title = link
            try:
                db.add_chat_to_folder(current_proj, title, link, 0)
            except Exception:
                pass

            try:
                await open_project_view(user_id, current_proj)
            except Exception:
                pass
            return

    if step == "WAIT_ANY_CONTENT" and p_id:
        if message.forward_from_chat:
            chat = message.forward_from_chat
            msg_id = getattr(message, "forward_from_message_id", None)

            if chat.username and msg_id:
                forward_ref = f"{chat.username}:{msg_id}"

                db.cursor.execute(
                    "UPDATE folders SET forward_ref = ?, content_text = NULL, content_photo = NULL, content_message_id = NULL WHERE id = ? AND user_id = ?",
                    (forward_ref, p_id, user_id),
                )
                db.commit_safe()

                await safe_delete(message)
                await admin_app.send_message(
                    user_id,
                    f"✅ **Розпізнано Репост!**\n"
                    f"Джерело: `@{chat.username}`\n"
                    f"ID поста: `{msg_id}`\n\n"
                    f"Воркери будуть пересилати це повідомлення.",
                )
                auth_states[user_id].pop("step", None)
                await open_project_view(user_id, p_id)
                return
            else:
                await admin_app.send_message(
                    user_id,
                    "⚠️ **Увага:** Це повідомлення з приватного каналу (без юзернейму).\n"
                    "Воркери не зможуть його переслати, якщо не є підписниками.\n"
                    "Я зберіг його просто як **Копію тексту**.",
                )

        text_value = message.text or message.caption or ""
        photo_id = message.photo.file_id if message.photo else None

        await safe_delete(message)

        db.cursor.execute(
            "UPDATE folders SET content_text = ?, content_photo = ?, forward_ref = NULL WHERE id = ? AND user_id = ?",
            (text_value, photo_id, p_id, user_id),
        )
        db.commit_safe()

        auth_states[user_id].pop("step", None)
        await open_project_view(user_id, p_id)
        return


    if step == "WAIT_TEMPLATE_NAME":
        name = (message.text or "").strip()
        data = state.get("payload")
        target_p_id = state.get("target_p_id")
        await safe_delete(message)

        if not name or not isinstance(data, dict) or not target_p_id:
            auth_states[user_id].pop("step", None)
            state.pop("payload", None)
            state.pop("target_p_id", None)
            await open_project_view(user_id, target_p_id or (p_id if p_id else 0))
            return

        db.add_template(user_id, name, data.get("text"), data.get("photo"))
        auth_states[user_id].pop("step", None)
        state.pop("payload", None)
        state.pop("target_p_id", None)
        await open_project_view(user_id, target_p_id)
        return

    if step == "WAIT_COPY_CONTENT" and p_id:
        if message.forward_from_chat:
            chat = message.forward_from_chat
            msg_id = getattr(message, "forward_from_message_id", None)
            if chat.username and msg_id:
                forward_ref = f"{chat.username}:{msg_id}"
                db.cursor.execute(
                    "UPDATE folders SET forward_ref = ?, content_text = NULL, content_photo = NULL, content_message_id = NULL WHERE id = ? AND user_id = ?",
                    (forward_ref, p_id, user_id),
                )
                db.commit_safe()
                await safe_delete(message)
                try:
                    await admin_app.send_message(
                        user_id,
                        f"✅ **Розпізнано Репост!**\n"
                        f"Джерело: `@{chat.username}`\n"
                        f"ID поста: `{msg_id}`\n\n"
                        f"Воркери будуть пересилати це повідомлення.",
                    )
                except Exception:
                    pass
                auth_states[user_id].pop("step", None)
                await open_project_view(user_id, p_id)
                return

        text_value = message.text or message.caption or ""
        photo_id = message.photo.file_id if message.photo else None
        await safe_delete(message)
        db.cursor.execute(
            "UPDATE folders SET content_text = ?, content_photo = ?, forward_ref = NULL, content_message_id = NULL WHERE id = ? AND user_id = ?",
            (text_value, photo_id, p_id, user_id),
        )
        db.commit_safe()
        auth_states[user_id].pop("step", None)
        await open_project_view(user_id, p_id)
        return

    if step == "WAIT_SPECIAL_CONTENT" and c_id:
        msg_id = message.id
        await safe_delete(message)
        db.execute_write(
            """
            UPDATE folder_chats
            SET is_special=1, special_message_id=?, special_timer_seconds=?
            WHERE id=? AND folder_id IN (SELECT id FROM folders WHERE user_id=?)
            """,
            (msg_id, 900, c_id, user_id),
        )
        auth_states[user_id].pop("step", None)
        chat = db.get_chat_by_id(c_id, user_id=user_id)
        await refresh_interface(user_id, "✅ Спец-пост збережено!", chat_settings_kb(c_id, chat[6]))
        return

    if step == "WAIT_PROJECT_PHOTO" and p_id and message.photo:
        media_dir = get_user_media_dir(user_id)
        path = os.path.join(media_dir, f"p_{p_id}.jpg")
        await message.download(path)
        await safe_delete(message)
        db.cursor.execute("UPDATE folders SET content_photo = ? WHERE id = ? AND user_id = ?", (path, p_id, user_id))
        db.commit_safe()
        auth_states[user_id].pop("step", None)
        await open_project_view(user_id, p_id)
        return

    is_forwarded_chat = bool(getattr(message, "forward_from_chat", None) or getattr(message, "sender_chat", None))

    # Якщо юзер пише/шле щось, але бот не чекає вводу -> Просто оновлюємо меню
    # Forwarded з каналу не видаляємо, щоб можна було використати /logid
    if not step:
        if is_forwarded_chat:
            await refresh_interface(
                user_id,
                "Щоб отримати ID цього каналу, напиши /logid (після пересланого поста).",
                main_menu_kb(user_id),
            )
            return

        await safe_delete(message)
        await refresh_interface(user_id, "👋 **Я тут!**\nВикористовуй кнопки меню.", main_menu_kb(user_id))
        return

    await safe_delete(message)

    try:
        if step == "WAIT_PM_GLOBAL_TEXT":
            content_text = text
            content_photo = None
            if getattr(message, "photo", None):
                try:
                    content_photo = message.photo.file_id
                except Exception:
                    content_photo = None

            try:
                row = db.cursor.execute(
                    "SELECT user_id FROM global_pm_settings WHERE user_id=?",
                    (user_id,),
                ).fetchone()
                if not row:
                    db.cursor.execute("INSERT INTO global_pm_settings (user_id) VALUES (?)", (user_id,))
                    db.commit_safe()

                db.cursor.execute(
                    "UPDATE global_pm_settings SET content_text=?, content_photo=? WHERE user_id=?",
                    (content_text, content_photo, user_id),
                )
                db.commit_safe()
            except Exception:
                pass

            auth_states[user_id].pop("step", None)
            await refresh_interface(user_id, "✅ Оновлено контент для ЛС.", main_menu_kb(user_id))
            return

        # PROJECT
        if step == "WAIT_PROJECT_NAME":
            p_type = state.get("draft_type", "group")
            p_id = db.add_folder(user_id, text, p_type)
            auth_states[user_id].pop("step", None)
            auth_states[user_id].pop("draft_type", None)
            await open_project_view(user_id, p_id)

        if step == "WAIT_PARSE_PARAM":
            p_id = state.get("project_id")
            param_type = state.get("param_type")
            await safe_delete(message)

            db_field = f"parse_{param_type}"
            try:
                db.cursor.execute(f"UPDATE folders SET {db_field}=? WHERE id=? AND user_id=?", (text.strip(), p_id, user_id))
                db.commit_safe()
            except Exception:
                pass

            auth_states[user_id].pop("step", None)

            msg_text = "🕷 **Налаштування Парсера (@PriceNFTbot)**\n\nОбери параметри:"
            try:
                await admin_app.edit_message_text(
                    chat_id=user_id,
                    message_id=state.get("interface_id"),
                    text=msg_text,
                    reply_markup=pm_parser_kb(db, p_id),
                )
            except Exception:
                pass
            return

        if step == "WAIT_CHAT_LINK" and payload:
            p_id = payload
            raw = (text or "").strip()

            def _normalize_one(s: str) -> str:
                v = (s or "").strip()
                if not v:
                    return ""
                v = v.replace("\u200b", "").strip()
                if v.startswith("https://t.me/"):
                    v = v.replace("https://t.me/", "").strip()
                if v.startswith("http://t.me/"):
                    v = v.replace("http://t.me/", "").strip()
                if v.startswith("t.me/"):
                    v = v.replace("t.me/", "").strip()
                if v.startswith("@"):
                    v = v[1:].strip()
                if v.startswith("+"):
                    v = v[1:].strip()
                v = v.split("?")[0].split("#")[0].strip()
                if "/" in v and "joinchat" not in v:
                    v = v.split("/")[0].strip()
                if not v:
                    return ""
                if v.lstrip("-").isdigit():
                    return v
                return "@" + v

            links = []
            if raw:
                try:
                    parts = re.split(r"[\n,]+", raw)
                except Exception:
                    parts = [raw]
                seen = set()
                for p in parts:
                    n = _normalize_one(p)
                    if not n:
                        continue
                    k = n.lower()
                    if k in seen:
                        continue
                    seen.add(k)
                    links.append(n)

            if links:
                try:
                    added = 0
                    with db.lock:
                        if hasattr(db, "add_chats_to_folder_bulk"):
                            added = int(db.add_chats_to_folder_bulk(p_id, links) or 0)
                        else:
                            for l in links:
                                try:
                                    if db.add_chat_to_folder(p_id, l, l, 0):
                                        added += 1
                                except Exception:
                                    pass
                except Exception:
                    pass

            auth_states[user_id].pop("step", None)
            await show_chats_page(user_id, p_id, 1, state.get("interface_id"), select_mode=False)
            return

        if step == "WAIT_PROJECT_TEXT":
            p_id = state.get("project_id") or state.get("payload")
            if not p_id:
                auth_states[user_id].pop("step", None)
                await refresh_interface(user_id, "⚠️ Error: project_id missing", main_menu_kb(user_id))
                return
            db.cursor.execute("UPDATE folders SET content_text = ? WHERE id = ? AND user_id = ?", (text, p_id, user_id))
            db.commit_safe()
            auth_states[user_id].pop("step", None)
            await open_project_view(user_id, p_id)

        # SEARCH & AUTO-JOIN
        elif step == "WAIT_SEARCH_QUERY":
            p_id = payload
            interface_id = state.get("interface_id")

            active_workers = db.get_active_accounts(user_id)
            if not active_workers:
                error_text = (
                    "❌ **Помилка пошуку!**\n\n"
                    "У тебе немає активних акаунтів (Воркерів).\n"
                    "Бот використовує їх для пошуку в Telegram.\n\n"
                    "👉 Спочатку натисни **'➕ Додати акаунт'** в головному меню."
                )

                back_kb = InlineKeyboardMarkup(
                    [[InlineKeyboardButton("🔙 Назад", callback_data=f"proj:open:{p_id}")]]
                )

                try:
                    await admin_app.edit_message_text(
                        chat_id=user_id,
                        message_id=interface_id,
                        text=error_text,
                        reply_markup=back_kb,
                    )
                except Exception:
                    await admin_app.send_message(user_id, error_text)

                auth_states[user_id].pop("step", None)
                return

            try:
                await admin_app.edit_message_text(
                    chat_id=user_id,
                    message_id=interface_id,
                    text=f"⏳ **Шукаю `{text}` через воркера...**",
                )
            except Exception:
                pass

            found, added, error = await search_groups_logic(user_id, p_id, text)

            back_kb = InlineKeyboardMarkup(
                [[InlineKeyboardButton("🔙 Назад до Проєкту", callback_data=f"proj:open:{p_id}")]]
            )

            if error:
                report_text = (
                    f"❌ **Пошук не вдався!**\n\n"
                    f"🔍 Запит: `{text}`\n"
                    f"⚠️ **Причина:** `{error}`\n\n"
                    f"Спробуй перепідключити акаунт."
                )
            else:
                workers = db.get_folder_accounts(p_id)
                if added > 0 and workers:
                    asyncio.create_task(run_auto_joiner(user_id, p_id))

                report_text = (
                    f"✅ **Пошук завершено!**\n"
                    f"🔍 Запит: `{text}`\n"
                    f"🌍 Знайдено: **{found}**\n"
                    f"🆕 Додано: **{added}**\n"
                    f"♻️ Дублікати: {found - added}"
                )

            try:
                await admin_app.edit_message_text(
                    chat_id=user_id,
                    message_id=interface_id,
                    text=report_text,
                    reply_markup=back_kb,
                )
            except Exception:
                msg = await admin_app.send_message(user_id, report_text, reply_markup=back_kb)
                auth_states[user_id]["interface_id"] = msg.id

            auth_states[user_id].pop("step", None)

        # TIMER
        elif step == "WAIT_TIMER_INPUT":
            c_id = state.get("target_chat_db_id")
            try:
                hrs = float(text.replace(",", "."))
                sec = int(hrs * 3600)
                db.cursor.execute(
                    """
                    UPDATE folder_chats
                    SET special_timer_seconds=?
                    WHERE id=? AND folder_id IN (SELECT id FROM folders WHERE user_id=?)
                    """,
                    (sec, c_id, user_id),
                )
                db.commit_safe()
                auth_states[user_id].pop("step", None)
                chat = db.get_chat_by_id(c_id, user_id=user_id)
                await refresh_interface(user_id, f"✅ Таймер: {hrs} год.", chat_settings_kb(c_id, chat[6]))
            except Exception:
                await refresh_interface(user_id, "❌ Введи число (напр 0.5).", cancel_kb(f"set_timer:{c_id}"))

        # AUTH FLOW
        elif step == "WAIT_PHONE":
            phone = text.replace(" ", "").strip()
            await refresh_interface(user_id, f"🔄 Підключаюсь до {phone}...", None)
            sess = f"session_{user_id}_{phone.replace('+', '')}"
            ensure_dir(get_user_sessions_dir(user_id))

            dev_conf = get_device_config(phone)
            new_cl = Client(
                name=sess,
                api_id=TDESKTOP_API_ID,
                api_hash=TDESKTOP_API_HASH,
                workdir=get_user_sessions_dir(user_id),
                device_model=dev_conf["model"],
                system_version=dev_conf["system"],
                app_version=dev_conf["app"],
            )
            await new_cl.connect()
            try:
                sent = await new_cl.send_code(phone)
            except Exception:
                sent = await new_cl.send_code(phone, force_sms=True)
            state.update({"client": new_cl, "phone": phone, "hash": sent.phone_code_hash, "step": "WAIT_CODE"})
            await refresh_interface(
                user_id,
                f"📩 **Введи код для {phone}:**\n\n"
                "Код прийде в Telegram/SMS залежно від налаштувань. Введи його ВРУЧНУ і не пересилай/не копіюй в інші чати, інакше Telegram може заблокувати вхід.",
                cancel_kb("auth:start"),
            )

        elif step == "WAIT_CODE":
            try:
                await state["client"].sign_in(state["phone"], state["hash"], text.strip())
                await finalize_login_inline(user_id, state["client"])
            except PhoneCodeExpired:
                try:
                    sent = await state["client"].send_code(state["phone"])
                except Exception:
                    sent = await state["client"].send_code(state["phone"], force_sms=True)
                state["hash"] = sent.phone_code_hash
                await refresh_interface(
                    user_id,
                    "⌛ Код протерміновано. Надіслав новий код. Введи його ще раз.",
                    cancel_kb("auth:start"),
                )
            except PhoneCodeInvalid:
                await refresh_interface(
                    user_id,
                    "❌ Код невірний. Спробуй ще раз.\n\n"
                    "Якщо Telegram пише, що вхід заблокований через 'код був поширений' — використовуй SMS або QR-логін.",
                    cancel_kb("auth:start"),
                )
            except SessionPasswordNeeded:
                state["step"] = "WAIT_PASS"
                await refresh_interface(user_id, "🔐 **Цей акаунт має пароль.**\nВведи його:", cancel_kb("auth:start"))
            except Exception as e:
                await refresh_interface(user_id, f"❌ Помилка: {e}", cancel_kb("auth:start"))

        elif step == "WAIT_PASS":
            try:
                await state["client"].check_password(text)
                await finalize_login_inline(user_id, state["client"])
            except Exception:
                await refresh_interface(user_id, "❌ Пароль невірний.", cancel_kb("auth:start"))

    except Exception as e:
        await refresh_interface(user_id, f"⚠️ Error: {e}", main_menu_kb(user_id))


@admin_app.on_message(filters.document & ~filters.me)
async def handle_file_import(client, message: Message):
    if not getattr(message, "from_user", None):
        return
    if not await ensure_user_access_message(message, silent=True):
        return
    user_id = int(message.from_user.id)
    state = auth_states.get(user_id, {})
    step = state.get("step")
    p_id = None

    if step == "WAIT_IMPORT_TXT_FILE":
        p_id = state.get("import_project_id")
    if not p_id:
        p_id = state.get("current_project_id")

    if not p_id and getattr(message, "document", None):
        file_name = (message.document.file_name or "").strip()
        m = re.match(r"^Project_(\d+)_Valid_Chats\.txt$", file_name, flags=re.IGNORECASE)
        if m:
            candidate = int(m.group(1))
            if ensure_project_access(user_id, candidate):
                p_id = candidate

    if not p_id:
        await message.reply(
            "⚠️ **Не вибрано проєкт для імпорту.**\n"
            "Відкрий проєкт -> `🛠 Інструменти` -> `📥 Імпорт (.txt)`, потім надішли файл."
        )
        return

    folder = db.get_folder_by_id(p_id, user_id=user_id)
    if not folder:
        await message.reply("⛔ Проєкт не знайдено або доступ заборонено.")
        return
    if (folder[9] if len(folder) > 9 else "group") != "group":
        await message.reply("⚠️ Імпорт груп доступний тільки для групових проєктів.")
        return

    if not (message.document and (message.document.file_name or "").endswith(".txt")):
        await message.reply("❌ Потрібен файл формат **.txt** (текстовий документ).")
        return

    status_msg = await message.reply("📥 **Завантажую та аналізую файл...**")

    try:
        file_bytes = await message.download(in_memory=True)
        file_content = file_bytes.getvalue().decode("utf-8", errors="ignore")
    except Exception as e:
        try:
            await status_msg.edit(f"❌ Не зміг прочитати файл: {e}")
        except Exception:
            pass
        return

    parsed_links = extract_group_links_from_text(file_content)
    total_found = len(parsed_links)
    if total_found == 0:
        await status_msg.edit(
            "❌ У файлі не знайдено валідних групових лінків.\n"
            "Очікуваний формат: `1 рядок = 1 лінк` (як в експорті)."
        )
        return

    existing_rows = db.execute_read_all(
        """
        SELECT fc.link
        FROM folder_chats fc
        JOIN folders f ON f.id = fc.folder_id
        WHERE fc.folder_id=? AND f.user_id=?
        """,
        (p_id, user_id),
    )
    existing_set = set((r[0] or "").strip().lower() for r in (existing_rows or []))

    to_insert = [l for l in parsed_links if l.lower() not in existing_set]
    duplicate_count = total_found - len(to_insert)

    added_count = 0
    if to_insert:
        if hasattr(db, "add_chats_to_folder_bulk"):
            added_count = int(db.add_chats_to_folder_bulk(p_id, to_insert) or 0)
        else:
            for link in to_insert:
                title = derive_chat_title_from_link(link)
                if db.add_chat_to_folder(p_id, title, link, 0):
                    added_count += 1

    report_text = (
        f"📥 **Масовий імпорт**\n"
        f"Знайдено лінків: {total_found}\n"
        f"✅ Нових у базі: {added_count}\n"
        f"♻️ Вже були: {duplicate_count}\n\n"
        f"⏸ Автовступ вимкнено.\n"
        f"Запусти вступ вручну кнопкою `🚀 Запустити вступ`."
    )

    await status_msg.edit(report_text)

    if step == "WAIT_IMPORT_TXT_FILE":
        auth_states.setdefault(user_id, {})["step"] = None
        auth_states[user_id].pop("import_project_id", None)

# --- CALLBACKS (INLINE) ---
@admin_app.on_callback_query()
async def handle_callbacks(client, callback: CallbackQuery):
    if not getattr(callback, "from_user", None):
        return
    if not await ensure_user_access_callback(callback, silent=True):
        try:
            await callback.answer("🔐 Немає доступу. Використай /start", show_alert=True)
        except Exception:
            pass
        return
    user_id = int(callback.from_user.id)
    data = callback.data

    print(f"👉 Натиснуто кнопку: {data}")

    if data == "pm:run_engine":
        data = "pm:run"

    def _extract_project_id(cb_data: str):
        try:
            parts = cb_data.split(":")
            if cb_data.startswith("proj:"):
                if len(parts) >= 3 and parts[2].lstrip("-").isdigit():
                    return int(parts[2])
            if cb_data.startswith("chat:"):
                if cb_data.startswith("chat:mode:select:") and len(parts) >= 5:
                    return int(parts[3])
                if cb_data.startswith("chat:mode:delete_selected:") and len(parts) >= 5:
                    return int(parts[3])
                if cb_data.startswith("chat:mode:cancel:") and len(parts) >= 5:
                    return int(parts[3])
                if cb_data.startswith("chat:toggle:") and len(parts) >= 5:
                    return int(parts[3])
                if cb_data.startswith("chat:set_timer:") and len(parts) >= 5:
                    return int(parts[3])
                if cb_data.startswith("chat:set_spec:") and len(parts) >= 5:
                    return int(parts[3])
                if cb_data.startswith("chat:del:") and len(parts) >= 5:
                    return int(parts[3])
            if cb_data.startswith("page:") and len(parts) >= 3 and parts[1].lstrip("-").isdigit():
                return int(parts[1])
            if cb_data.startswith("select_chat:") and len(parts) >= 3 and parts[2].lstrip("-").isdigit():
                return int(parts[2])
            if cb_data.startswith("stop_join:") and len(parts) >= 2 and parts[1].lstrip("-").isdigit():
                return int(parts[1])
        except Exception:
            return None
        return None

    try:
        p_id_check = _extract_project_id(data)
        if p_id_check is not None and not ensure_project_access(user_id, p_id_check):
            await callback.answer("⛔ Доступ до проєкту заборонено", show_alert=True)
            return

        if data.startswith("chat:"):
            parts = data.split(":")
            c_id = None
            if data.startswith("chat:toggle:") and len(parts) >= 5:
                c_id = int(parts[2])
            elif data.startswith("chat:set_timer:") and len(parts) >= 5:
                c_id = int(parts[2])
            elif data.startswith("chat:set_spec:") and len(parts) >= 5:
                c_id = int(parts[2])
            elif data.startswith("chat:del:") and len(parts) >= 5:
                c_id = int(parts[2])
            if c_id is not None and not ensure_chat_access(user_id, c_id):
                await callback.answer("⛔ Доступ до групи заборонено", show_alert=True)
                return

        if data.startswith("tmpl:"):
            parts = data.split(":")
            t_id = None
            if data.startswith("tmpl:view:") and len(parts) >= 3:
                t_id = int(parts[2])
            elif data.startswith("tmpl:apply:") and len(parts) >= 3:
                t_id = int(parts[2])
            elif data.startswith("tmpl:del:") and len(parts) >= 3:
                t_id = int(parts[2])
            if t_id is not None and not ensure_template_access(user_id, t_id):
                await callback.answer("⛔ Доступ до шаблону заборонено", show_alert=True)
                return

        if data.startswith("acc:"):
            parts = data.split(":")
            phone = None
            if data.startswith("acc:manage:") and len(parts) >= 3:
                phone = parts[2]
            elif data.startswith("acc:open_panel:") and len(parts) >= 3:
                phone = parts[2]
            elif data.startswith("acc:del:") and len(parts) >= 3:
                phone = parts[2]
            if phone and not ensure_account_access(user_id, phone):
                await callback.answer("⛔ Доступ до акаунта заборонено", show_alert=True)
                return
    except Exception:
        await callback.answer("⛔ Некоректні дані", show_alert=True)
        return

    if data.startswith("owner:"):
        if not is_owner(user_id):
            await callback.answer("⛔ Доступ заборонено", show_alert=True)
            return

        if data == "owner:panel":
            auth_states.setdefault(user_id, {})["step"] = None
            await callback.message.edit_text(
                "🛡 **Admin Panel**\n\nОбери дію для керування доступом і сервісом.",
                reply_markup=owner_admin_panel_kb(),
            )
            await callback.answer()
            return

        if data == "owner:back":
            auth_states.setdefault(user_id, {})["step"] = None
            await refresh_interface(user_id, "Головне меню", main_menu_kb(user_id))
            await callback.answer()
            return

        if data == "owner:invite:create_prompt":
            owner_state = auth_states.setdefault(user_id, {})
            owner_state["step"] = "WAIT_OWNER_INVITE_DAYS"
            owner_state["interface_id"] = callback.message.id
            await callback.message.edit_text(
                "🎟 **Створення одноразового інвайта**\n\n"
                "Введи кількість днів дії коду (`1..30`).\n"
                "Надішли `0`, якщо код має бути без строку дії.",
                reply_markup=owner_panel_back_kb(),
            )
            await callback.answer()
            return

        if data == "owner:invite:list":
            await callback.message.edit_text(
                format_owner_invites(limit=30),
                reply_markup=owner_admin_panel_kb(),
            )
            await callback.answer()
            return

        if data == "owner:invite:revoke_prompt":
            owner_state = auth_states.setdefault(user_id, {})
            owner_state["step"] = "WAIT_OWNER_INVITE_REVOKE_CODE"
            owner_state["interface_id"] = callback.message.id
            await callback.message.edit_text(
                "♻️ **Відкликання інвайта**\n\nНадішли код, який потрібно відкликати.",
                reply_markup=owner_panel_back_kb(),
            )
            await callback.answer()
            return

        if data == "owner:users:list":
            await callback.message.edit_text(
                format_owner_users(limit=80),
                reply_markup=owner_admin_panel_kb(),
            )
            await callback.answer()
            return

        if data == "owner:user:block_prompt":
            owner_state = auth_states.setdefault(user_id, {})
            owner_state["step"] = "WAIT_OWNER_BLOCK_USER"
            owner_state["interface_id"] = callback.message.id
            await callback.message.edit_text(
                "🚫 **Блокування користувача**\n\nНадішли `user_id`, якого потрібно заблокувати.",
                reply_markup=owner_panel_back_kb(),
            )
            await callback.answer()
            return

        if data == "owner:user:unblock_prompt":
            owner_state = auth_states.setdefault(user_id, {})
            owner_state["step"] = "WAIT_OWNER_UNBLOCK_USER"
            owner_state["interface_id"] = callback.message.id
            await callback.message.edit_text(
                "✅ **Розблокування користувача**\n\nНадішли `user_id`, якого потрібно розблокувати.",
                reply_markup=owner_panel_back_kb(),
            )
            await callback.answer()
            return

        if data == "owner:worker:unlock_prompt":
            owner_state = auth_states.setdefault(user_id, {})
            owner_state["step"] = "WAIT_OWNER_UNLOCK_WORKER"
            owner_state["interface_id"] = callback.message.id
            await callback.message.edit_text(
                "🔓 **Розблокувати воркера**\n\n"
                "Надішли `phone` або `account_id` для зняття lock.",
                reply_markup=owner_panel_back_kb(),
            )
            await callback.answer()
            return

        if data == "owner:sessions:check":
            auth_states.setdefault(user_id, {})["step"] = None
            try:
                await callback.message.edit_text(
                    "🧾 **Запускаю перевірку сесій...**\nЗачекай, будь ласка.",
                    reply_markup=owner_admin_panel_kb(),
                )
            except Exception:
                pass
            asyncio.create_task(run_owner_sessions_audit(user_id, status_msg_id=callback.message.id))
            await callback.answer("OK")
            return

        await callback.answer("Невідома дія", show_alert=True)
        return

    if data == "pm:live_start":
        await callback.message.edit_text(
            "⏳ **Створюю Live-сесію...**\nПідключаю воркера до @PriceNFTbot. Це займе ~5 секунд..."
        )

        worker_phone = await get_best_pm_worker(user_id)
        if not worker_phone:
            await callback.message.edit_text("❌ Немає живих воркерів!")
            return

        sess = f"session_{user_id}_{worker_phone.replace('+', '')}"
        proxy_config = None
        try:
            raw_proxy = db.get_proxy(worker_phone, user_id=user_id) if hasattr(db, "get_proxy") else None
            proxy_config = format_pyrogram_proxy(raw_proxy)
        except Exception:
            proxy_config = None

        try:
            dev_conf = get_device_config(worker_phone)
        except Exception:
            dev_conf = {"model": "PC", "system": "Win10", "app": "4.10"}

        worker = Client(
            name=sess,
            workdir=get_user_sessions_dir(user_id),
            api_id=TDESKTOP_API_ID,
            api_hash=TDESKTOP_API_HASH,
            proxy=proxy_config,
            device_model=dev_conf["model"],
            system_version=dev_conf["system"],
            app_version=dev_conf["app"],
            no_updates=True,
        )

        lock = get_session_lock(sess)
        async with lock:
            try:
                await worker.connect()
                await worker.send_message("PriceNFTbot", "/search")
                await asyncio.sleep(4)

                target_msg = None
                async for m in worker.get_chat_history("PriceNFTbot", limit=8):
                    if getattr(m, "reply_markup", None) and hasattr(m.reply_markup, "inline_keyboard"):
                        target_msg = m
                        break

                if not target_msg:
                    await callback.message.edit_text("❌ @PriceNFTbot не віддав меню.")
                    return

                btns = []
                for r_idx, row in enumerate(target_msg.reply_markup.inline_keyboard):
                    row_btns = []
                    for c_idx, btn in enumerate(row):
                        txt = getattr(btn, "text", "🔘")
                        row_btns.append(
                            InlineKeyboardButton(txt, callback_data=f"pm:live:{r_idx}:{c_idx}")
                        )
                    btns.append(row_btns)

                btns.append([InlineKeyboardButton("❌ Закрити", callback_data="close_list")])

                msg_text = target_msg.text or "Обери дію:"
                auth_states.setdefault(user_id, {})["pm_live_phone"] = worker_phone

                await callback.message.edit_text(
                    f"📡 **LIVE-ТРАНСЛЯЦІЯ (@PriceNFTbot)**\n\n_{msg_text}_",
                    reply_markup=InlineKeyboardMarkup(btns),
                )
            except Exception as e:
                await callback.message.edit_text(f"Помилка підключення: {e}")
            finally:
                try:
                    await worker.disconnect()
                except Exception:
                    pass
        return

    if data.startswith("pm:live:"):
        parts = data.split(":")
        r_idx = int(parts[2])
        c_idx = int(parts[3])

        await callback.message.edit_reply_markup(
            InlineKeyboardMarkup(
                [[InlineKeyboardButton("⏳ Воркер тисне кнопку...", callback_data="ignore")]]
            )
        )

        worker_phone = auth_states.get(user_id, {}).get("pm_live_phone") or await get_best_pm_worker(user_id)
        if not worker_phone:
            await callback.message.edit_text("❌ Немає живих воркерів!")
            return

        sess = f"session_{user_id}_{worker_phone.replace('+', '')}"
        proxy_config = None
        try:
            raw_proxy = db.get_proxy(worker_phone, user_id=user_id) if hasattr(db, "get_proxy") else None
            proxy_config = format_pyrogram_proxy(raw_proxy)
        except Exception:
            proxy_config = None

        try:
            dev_conf = get_device_config(worker_phone)
        except Exception:
            dev_conf = {"model": "PC", "system": "Win10", "app": "4.10"}

        worker = Client(
            name=sess,
            workdir=get_user_sessions_dir(user_id),
            api_id=TDESKTOP_API_ID,
            api_hash=TDESKTOP_API_HASH,
            proxy=proxy_config,
            device_model=dev_conf["model"],
            system_version=dev_conf["system"],
            app_version=dev_conf["app"],
            no_updates=True,
        )

        async def _safe_cb(chat_id, msg_id, cb_data):
            try:
                try:
                    await worker.request_callback_answer(chat_id, msg_id, cb_data, timeout=5)
                except TypeError:
                    await worker.request_callback_answer(chat_id, msg_id, cb_data)
            except Exception:
                pass

        lock = get_session_lock(sess)
        async with lock:
            try:
                await worker.connect()

                target_msg = None
                async for m in worker.get_chat_history("PriceNFTbot", limit=8):
                    if getattr(m, "reply_markup", None) and hasattr(m.reply_markup, "inline_keyboard"):
                        target_msg = m
                        break

                if not target_msg:
                    await callback.message.edit_text("❌ Загубив меню.")
                    return

                try:
                    original_btn = target_msg.reply_markup.inline_keyboard[r_idx][c_idx]
                    btn_data = original_btn.callback_data
                    btn_text = getattr(original_btn, "text", "")
                except Exception:
                    await callback.message.edit_text(
                        "❌ Меню змінилося. Почни заново.",
                        reply_markup=InlineKeyboardMarkup(
                            [[InlineKeyboardButton("🔄 Перезапустити", callback_data="pm:live_start")]]
                        ),
                    )
                    return

                await _safe_cb(target_msg.chat.id, target_msg.id, btn_data)

                if "Найти" in btn_text or "🔍" in btn_text:
                    await callback.message.edit_text(
                        "🔍 **Шукаю юзерів...**\nPriceNFTbot генерує список. Чекаю 7 секунд..."
                    )
                    await asyncio.sleep(7)

                    found_users = []
                    async for m in worker.get_chat_history("PriceNFTbot", limit=15):
                        if not getattr(m, "text", None):
                            continue
                        found = re.findall(r"@([a-zA-Z0-9_]{5,32})", m.text)
                        for u in found:
                            uu = u.lower()
                            if uu != "pricenftbot" and uu not in found_users:
                                found_users.append(uu)

                    if not found_users:
                        await callback.message.edit_text(
                            "⚠️ Нікого не знайдено за цими параметрами.",
                            reply_markup=InlineKeyboardMarkup(
                                [[InlineKeyboardButton("🔄 Почати заново", callback_data="pm:live_start")]]
                            ),
                        )
                        return

                    auth_states.setdefault(user_id, {})["pm_live_found_users"] = found_users

                    await callback.message.edit_text(
                        f"✅ **ПОШУК УСПІШНИЙ!**\n\n"
                        f"🎯 Знайдено людей: **{len(found_users)}**\n\n"
                        f"Тепер ти можеш запустити двигун розсилки.",
                        reply_markup=InlineKeyboardMarkup(
                            [[InlineKeyboardButton("🚀 ЗАПУСТИТИ РОЗСИЛКУ", callback_data="pm:run")]]
                        ),
                    )
                    return

                await asyncio.sleep(2.5)

                new_target = None
                async for m in worker.get_chat_history("PriceNFTbot", limit=6):
                    if getattr(m, "reply_markup", None) and hasattr(m.reply_markup, "inline_keyboard"):
                        new_target = m
                        break

                if not new_target:
                    await callback.message.edit_text("❌ PriceNFTbot не оновив меню.")
                    return

                btns = []
                for new_r_idx, row in enumerate(new_target.reply_markup.inline_keyboard):
                    row_btns = []
                    for new_c_idx, btn in enumerate(row):
                        txt = getattr(btn, "text", "🔘")
                        row_btns.append(
                            InlineKeyboardButton(txt, callback_data=f"pm:live:{new_r_idx}:{new_c_idx}")
                        )
                    btns.append(row_btns)

                btns.append([InlineKeyboardButton("❌ Закрити", callback_data="close_list")])
                msg_text = new_target.text or "Обери дію:"
                await callback.message.edit_text(
                    f"📡 **LIVE-ТРАНСЛЯЦІЯ (@PriceNFTbot)**\n\n_{msg_text}_",
                    reply_markup=InlineKeyboardMarkup(btns),
                )

            except Exception as e:
                await callback.message.edit_text(f"Помилка: {e}")
            finally:
                try:
                    await worker.disconnect()
                except Exception:
                    pass
        return

    if data.startswith("pm:fetch_menu:"):
        filter_name = data.split(":")[2]

        try:
            await callback.answer("⏳ Збираю всі сторінки...", show_alert=False)
        except Exception:
            pass

        print(f"✅ Запускаю парсер для: {filter_name}")
        await callback.message.edit_text(
            f"⏳ **Підключаюсь до @PriceNFTbot...**\nЗбираю ВСІ сторінки для `{filter_name}`. Це займе ~10 секунд..."
        )

        options, error = await fetch_pricenft_options(user_id, filter_name)
        if error or not options:
            await callback.message.edit_text(
                f"{error or '❌ Пустий список'}",
                reply_markup=InlineKeyboardMarkup(
                    [[InlineKeyboardButton("🔙 Назад", callback_data="pm:filters")]]
                ),
            )
            return

        auth_states.setdefault(user_id, {})["last_fetched_options"] = options
        auth_states.setdefault(user_id, {})["current_filter_name"] = filter_name

        callback.data = "pm:page:0"
        await handle_callbacks(client, callback)
        return

    if data.startswith("pm:page:"):
        page = int(data.split(":")[2])
        options = auth_states.get(user_id, {}).get("last_fetched_options", [])
        filter_name = auth_states.get(user_id, {}).get("current_filter_name", "Опція")

        ITEMS_PER_PAGE = 40
        total_pages = (len(options) + ITEMS_PER_PAGE - 1) // ITEMS_PER_PAGE if options else 1
        if page < 0:
            page = 0
        if page > max(0, total_pages - 1):
            page = max(0, total_pages - 1)

        start_idx = page * ITEMS_PER_PAGE
        end_idx = start_idx + ITEMS_PER_PAGE
        current_options = options[start_idx:end_idx]

        btns = []
        row_btns = []
        for opt in current_options:
            safe_opt_data = opt[:20]
            row_btns.append(
                InlineKeyboardButton(opt, callback_data=f"pm:save_f:{filter_name}:{safe_opt_data}")
            )
            if len(row_btns) == 2:
                btns.append(row_btns)
                row_btns = []
        if row_btns:
            btns.append(row_btns)

        nav_row = []
        if page > 0:
            nav_row.append(InlineKeyboardButton("⬅️ Назад", callback_data=f"pm:page:{page-1}"))
        if page < total_pages - 1:
            nav_row.append(InlineKeyboardButton("Вперед ➡️", callback_data=f"pm:page:{page+1}"))
        if nav_row:
            btns.append(nav_row)

        btns.append([InlineKeyboardButton("🔙 Скасувати вибір", callback_data="pm:filters")])

        await callback.message.edit_text(
            f"👇 **Обери {filter_name}** (Сторінка {page+1}/{total_pages}):\n"
            f"_(Зібрано {len(options)} варіантів)_",
            reply_markup=InlineKeyboardMarkup(btns),
        )
        return

    if data.startswith("proj:tools:"):
        p_id = int(data.split(":")[2])
        await callback.answer()
        kb = InlineKeyboardMarkup(
            [
                [InlineKeyboardButton("📄 Експорт (.txt)", callback_data=f"proj:export_txt:{p_id}")],
                [InlineKeyboardButton("📥 Імпорт (.txt)", callback_data=f"proj:import_txt:{p_id}")],
                [InlineKeyboardButton("📁 Експорт (Папка)", callback_data=f"proj:export_folder:{p_id}")],
                [InlineKeyboardButton("🚀 Примусовий Вступ (Всі)", callback_data=f"proj:force_join:{p_id}")],
                [InlineKeyboardButton("🔙 Назад до проєкту", callback_data=f"proj:menu:{p_id}")],
            ]
        )
        await callback.message.edit_text("🛠 **Інструменти проєкту**", reply_markup=kb)
        return

    if data.startswith("proj:chats_stats:"):
        p_id = int(data.split(":")[2])
        stats = db.get_group_stats(p_id)

        text = (
            f"📊 **Аналітика бази груп (Проєкт P{p_id})**\n\n"
            f"Всього груп у базі: **{stats['total']}**\n\n"
            f"🟢 **Активні:** {stats['active']} *(туди можна писати)*\n"
            f"🟡 **Карантин (SlowMode):** {stats['quarantine']} *(таймер очікування)*\n"
            f"🟠 **Premium-only:** {stats['premium']} *(закриті для звичайних)*\n"
            f"🔴 **Мертві лінки:** {stats['dead']} *(видалені/недоступні)*\n\n"
            f"ℹ️ _Бот автоматично запам'ятовує бани індивідуально для кожного воркера (Матриця). Мертві лінки ігноруються системою, тому видаляти їх необов'язково._"
        )

        kb = InlineKeyboardMarkup(
            [
                [InlineKeyboardButton("🔄 Обнулити всі бани та таймери", callback_data=f"proj:reset_matrix:{p_id}")],
                [InlineKeyboardButton("🔙 Назад до проєкту", callback_data=f"proj:menu:{p_id}")],
            ]
        )
        await callback.message.edit_text(text, reply_markup=kb)
        return

    if data.startswith("proj:reset_matrix:"):
        p_id = int(data.split(":")[2])

        try:
            db.execute_write(
                "UPDATE folder_chats SET status='active', timeout_until=0 WHERE folder_id=? AND status != 'dead_link'",
                (p_id,),
                commit=False,
            )
        except Exception:
            pass

        try:
            db.execute_write(
                """
                DELETE FROM worker_chat_status
                WHERE chat_id IN (
                    SELECT id FROM folder_chats WHERE folder_id=?
                )
                """,
                (p_id,),
                commit=False,
            )
        except Exception:
            pass

        db.commit_safe()

        await callback.answer("✅ Всі таймери, мути та бани обнулені!", show_alert=True)
        callback.data = f"proj:chats_stats:{p_id}"
        await handle_callbacks(client, callback)
        return

    if data.startswith("pm:save_f:"):
        parts = data.split(":")
        filter_name = parts[2]
        safe_opt_data = parts[3]

        full_name = safe_opt_data
        saved_options = auth_states.get(user_id, {}).get("last_fetched_options", [])
        for opt in saved_options:
            if opt.startswith(safe_opt_data):
                full_name = opt
                break

        db_col = {"Модель": "parse_model", "Фон": "parse_bg", "Узор": "parse_pattern"}.get(filter_name)
        if db_col:
            try:
                db.cursor.execute(
                    f"UPDATE global_pm_settings SET {db_col}=? WHERE user_id=?",
                    (full_name, user_id),
                )
                db.commit_safe()
            except Exception:
                pass

        try:
            await callback.answer(f"✅ Збережено: {full_name}")
        except Exception:
            pass

        callback.data = "pm:filters"
        await handle_callbacks(client, callback)
        return

    if data == "pm:reset_filters":
        try:
            db.cursor.execute(
                "UPDATE global_pm_settings SET parse_model=NULL, parse_bg=NULL, parse_pattern=NULL WHERE user_id=?",
                (user_id,),
            )
            db.commit_safe()
        except Exception:
            pass
        try:
            await callback.answer("🗑 Фільтри скинуто!")
        except Exception:
            pass

        callback.data = "pm:filters"
        await handle_callbacks(client, callback)
        return

    if data == "pm:filters":
        row = db.cursor.execute(
            "SELECT parse_model, parse_bg, parse_pattern FROM global_pm_settings WHERE user_id=?",
            (user_id,),
        ).fetchone()
        if not row:
            try:
                db.cursor.execute("INSERT INTO global_pm_settings (user_id) VALUES (?)", (user_id,))
                db.commit_safe()
            except Exception:
                pass
            row = (None, None, None)

        model = row[0] if row and row[0] else "❌ Не вибрано"
        bg = row[1] if row and row[1] else "♾ Будь-який"
        pattern = row[2] if row and row[2] else "♾ Будь-який"

        kb = InlineKeyboardMarkup(
            [
                [InlineKeyboardButton(f"💎 Модель: {model}", callback_data="pm:fetch_menu:Модель")],
                [InlineKeyboardButton(f"🎨 Фон: {bg}", callback_data="pm:fetch_menu:Фон")],
                [InlineKeyboardButton(f"✨ Узор: {pattern}", callback_data="pm:fetch_menu:Узор")],
                [InlineKeyboardButton("🗑 Скинути всі фільтри", callback_data="pm:reset_filters")],
                [InlineKeyboardButton("🚀 ЗАПУСТИТИ РОЗСИЛКУ", callback_data="pm:run")],
            ]
        )

        try:
            await callback.answer()
        except Exception:
            pass

        await callback.message.edit_text(
            "⚙️ **Налаштування Пошуку (@PriceNFTbot)**\n\n"
            "Обери параметри для парсингу. При натисканні бот автоматично завантажить доступні варіанти з PriceNFTbot!",
            reply_markup=kb,
        )
        return

    if data == "pm:run":
        if user_id in pm_global_tasks and not pm_global_tasks[user_id].done():
            await callback.answer("⚠️ Процес уже запущений!", show_alert=True)
            return

        pm_global_tasks[user_id] = asyncio.create_task(
            run_pm_engine(
                admin_app=admin_app,
                db=db,
                user_id=user_id,
                p_id=None,
                get_best_worker=get_best_worker,
                get_device_config=get_device_config,
                get_session_lock=get_session_lock,
                mix_homoglyphs=mix_homoglyphs,
                parse_spintax=parse_spintax,
                prepare_unique_photo_payload=prepare_unique_photo_payload,
                SESSIONS_DIR=get_user_sessions_dir(user_id),
                TDESKTOP_API_ID=TDESKTOP_API_ID,
                TDESKTOP_API_HASH=TDESKTOP_API_HASH,
                try_acquire_worker_lock=try_acquire_worker_lock,
                release_worker_lock=release_worker_lock,
            )
        )
        await callback.answer("🚀 Запуск...")
        return

    if data == "pm:stop":
        t = pm_global_tasks.get(user_id)
        if t and not t.done():
            t.cancel()
        pm_global_tasks.pop(user_id, None)
        await callback.answer("🛑 Зупинено")
        return

    if data.startswith("set_mode:"):
        mode = data.split(":")[1]
        auth_states.setdefault(user_id, {})["global_mode"] = mode

        mode_text = "Груп 📢" if mode == "group" else "Особистих Повідомлень (ЛС) 👤"

        try:
            await callback.message.delete()
        except Exception:
            pass

        await refresh_interface(
            user_id,
            f"✅ **Режим встановлено:** Розсилка для {mode_text}\n\nВикористовуй меню нижче 👇\n_(Щоб змінити режим, напиши /start)_",
            main_menu_kb(user_id),
        )
        return

    if data.startswith("stop_join:"):
        p_id = int(data.split(":")[1])
        active_join_processes[user_id] = False
        await callback.answer("⏳ Зупиняю воркерів... Зачекайте завершення поточної операції.")
        return

    if data.startswith("proj:toggle_join:"):
        p_id = int(data.split(":")[2])
        new_state = db.toggle_join_mode(p_id, user_id=user_id)

        is_running = _is_project_running(p_id)
        try:
            await callback.message.edit_reply_markup(project_dashboard_kb(p_id, is_running))
        except Exception:
            pass

        status = "УВІМКНЕНО" if new_state else "ВИМКНЕНО"
        await callback.answer(f"Вступ у нові групи: {status}")
        return

    if data.startswith("proj:toggle_dist:"):
        p_id = int(data.split(":")[2])
        new_state = db.toggle_dist_mode(p_id, user_id=user_id)

        is_running = (p_id in project_tasks and not project_tasks[p_id].done())
        try:
            await callback.message.edit_reply_markup(project_dashboard_kb(p_id, is_running))
        except Exception:
            pass

        status = "УВІМКНЕНО" if new_state else "ВИМКНЕНО"
        await callback.answer(f"Режим розподілу: {status}")
        return

    if data.startswith("create_proj:"):
        p_type = data.split(":")[1]

        auth_states[user_id]["step"] = "WAIT_PROJECT_NAME"
        auth_states[user_id]["draft_type"] = p_type

        type_name = "Груп" if p_type == "group" else "Особистих Повідомлень"
        await callback.message.edit_text(
            f"✍️ **Введи назву проєкту для розсилки ({type_name}):**",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("❌ Скасувати", callback_data="nav:back_to_list")]]
            ),
        )
        return

    if data.startswith("proj:export_txt:"):
        p_id = int(data.split(":")[2])
        data = f"proj:export:{p_id}"

    if data.startswith("proj:import_txt:"):
        p_id = int(data.split(":")[2])
        cur_state = auth_states.get(user_id, {})
        auth_states[user_id] = {
            **cur_state,
            "step": "WAIT_IMPORT_TXT_FILE",
            "import_project_id": p_id,
            "interface_id": callback.message.id,
        }
        await callback.message.edit_text(
            "📥 **Імпорт груп з .txt**\n\n"
            "Надішли `.txt` файл документом.\n"
            "Підтримується формат експорту: **1 рядок = 1 лінк групи**.",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🔙 Назад до проєкту", callback_data=f"proj:menu:{p_id}")]]
            ),
        )
        await callback.answer()
        return

    if data.startswith("proj:export_folder:"):
        await callback.answer("⚠️ Експорт папки Telegram ще не реалізовано.", show_alert=True)
        return

    if data.startswith("pm:parse:"):
        p_id = int(data.split(":")[2])
        data = f"pm:filters:{p_id}"
        return

    if data.startswith("parse_set:"):
        parts = data.split(":")
        param_type = parts[1]
        p_id = int(parts[2])

        auth_states[user_id] = {
            "step": "WAIT_PARSE_PARAM",
            "param_type": param_type,
            "project_id": p_id,
            "interface_id": callback.message.id,
        }

        param_name = {"model": "Модель", "bg": "Фон", "pattern": "Узор"}.get(param_type, param_type)
        await callback.message.edit_text(
            f"✍️ **Введи точну назву для параметру «{param_name}»**\n_(Наприклад: Durov's Cap, або Silver Screen)_",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🔙 Скасувати", callback_data=f"pm:filters:{p_id}")]]
            ),
        )
        return

    if data.startswith("parse_reset:"):
        p_id = int(data.split(":")[1])
        db.execute_write(
            "UPDATE folders SET parse_model=NULL, parse_bg=NULL, parse_pattern=NULL WHERE id=? AND user_id=?",
            (p_id, user_id),
        )
        try:
            await callback.message.edit_reply_markup(pm_parser_kb(db, p_id))
        except Exception:
            pass
        return

    if data.startswith("parse_start:"):
        await callback.answer("⚠️ Парсер-черга вимкнена. Використовуй запуск 'ПОШУК + РОЗСИЛКУ'.", show_alert=True)
        return

    if data.startswith("pm:users:"):
        await callback.answer("⚠️ База юзерів для ПП ще не реалізована.", show_alert=True)
        return

    if data.startswith("pm:import:"):
        await callback.answer("⚠️ Імпорт юзерів для ПП ще не реалізовано.", show_alert=True)
        return

    if data.startswith("pm:settings:"):
        await callback.answer("⚠️ Налаштування лімітів для ПП ще не реалізовано.", show_alert=True)
        return

    if data.startswith("proj:export:"):
        p_id = int(data.split(":")[2])

        chats = db.cursor.execute(
            """
            SELECT link FROM folder_chats
            WHERE folder_id = ?
              AND COALESCE(status, '') NOT IN ('forbidden', 'invalid', 'dead_chat', 'invalid_link')
            """,
            (p_id,),
        ).fetchall()

        links = [c[0] for c in chats if c and c[0]]
        if not links:
            await callback.answer("❌ Немає активних груп для експорту!", show_alert=True)
            return

        await callback.answer("⏳ Формую файл...")

        import io

        content = "\n".join(links)
        bio = io.BytesIO(content.encode("utf-8"))
        bio.name = f"Project_{p_id}_Valid_Chats.txt"

        project = db.get_folder_by_id(p_id, user_id=user_id)
        project_name = project[2] if project else str(p_id)

        caption = (
            f"📁 **Експорт бази груп**\n"
            f"🔹 Проєкт: `{project_name}`\n"
            f"✅ Живих груп: **{len(links)}**\n\n"
            f"💡 *Цей файл можна переслати іншим або використати для імпорту в новий проєкт бота.*"
        )

        try:
            await admin_app.send_document(user_id, document=bio, caption=caption)
        except Exception:
            pass
        return

    if data == "nav:back_to_list":
        state = auth_states.get(user_id, {})
        if state.get("interface_id"):
            try:
                await client.delete_messages(user_id, state["interface_id"])
            except Exception:
                pass
        if state.get("nav_msg_id"):
            try:
                await client.delete_messages(user_id, state["nav_msg_id"])
            except Exception:
                pass

        cleanup_state(user_id)
        await refresh_interface(user_id, "📂 **Список проєктів:**", projects_list_kb(db.get_user_folders(user_id)))
        return

    if data.startswith("acc:manage:"):
        phone = data.split(":")[2]

        row = db.cursor.execute(
            "SELECT role FROM accounts WHERE phone=? AND user_id=?",
            (phone, user_id),
        ).fetchone()
        current_role = row[0] if row else "core"
        role_text = "🟠 Зробити Резервним" if current_role == "core" else "🟢 Зробити Основним"

        text = (
            f"🤖 **Акаунт:** `{phone}`\n"
            f"Поточна роль: {'Основа' if current_role == 'core' else 'Резерв'}\n"
            f"Обери дію:"
        )
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("⚙️ Панель керування", callback_data=f"acc:open_panel:{phone}")],
            [InlineKeyboardButton("🗑 Видалити акаунт", callback_data=f"acc:del:{phone}")],
            [InlineKeyboardButton("🔙 Назад до списку", callback_data="acc:list")],
        ])
        await callback.message.edit_text(text, reply_markup=kb)
        return

    if data.startswith("acc:open_panel:"):
        phone = data.split(":")[2]

        # Переключаємо в Reply-режим керування акаунтом
        cur_state = auth_states.get(user_id, {})
        auth_states[user_id] = {
            "step": "ACCOUNT_CONTROL_PANEL",
            "selected_phone": phone,
            "interface_id": cur_state.get("interface_id"),
        }

        try:
            await callback.answer("Відкрив панель керування")
        except Exception:
            pass

        await refresh_interface(user_id, f"🤖 **Керування:** `{phone}`", account_control_kb(phone))
        return

    if data == "acc:list":
        accounts = db.get_active_accounts(user_id)
        if not accounts:
            await callback.message.edit_text("🤷‍♂️ Список пустий.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ Закрити список", callback_data="close_list")]]))
            return

        msg_text = "🤖 **Керування Воркерами**\n\n🟢 Основа | 🟠 Резерв | 🟡 Flood | 💀 Мертвий\n🌍 — Підключено проксі"
        btns = []
        now = int(time.time())

        acc_data = db.cursor.execute(
            "SELECT phone, username, status, next_action_time, name, role, proxy_ip FROM accounts WHERE user_id=?",
            (user_id,),
        ).fetchall()

        for acc in acc_data:
            phone, username, status, next_action, name, role, proxy_ip = acc

            icon = "🟢"
            if status == "dead":
                icon = "💀"
            elif status == "floodwait" and (next_action or 0) > now:
                icon = "🟡"
            elif role == "reserve":
                icon = "🟠"

            proxy_icon = "🌍" if proxy_ip else ""
            display_name = name if name else (username or phone)
            label = f"{icon} {display_name} | {phone} {proxy_icon}".strip()
            btns.append([InlineKeyboardButton(label, callback_data=f"acc:manage:{phone}")])

        btns.append([InlineKeyboardButton("❌ Закрити список", callback_data="close_list")])
        await callback.message.edit_text(msg_text, reply_markup=InlineKeyboardMarkup(btns))
        return

    if data.startswith("acc:del:"):
        phone = data.split(":")[2]
        db.soft_delete_account(user_id, phone)
        await callback.answer("🗑 Акаунт видалено.")
        try:
            await callback.message.delete()
        except Exception:
            pass
        return

    if data.startswith("edit:text:"):
        p_id = int(data.split(":")[2])
        auth_states[user_id] = {"step": "WAIT_PROJECT_TEXT", "payload": p_id}
        await callback.message.reply("✍️ **Введи новий текст розсилки:**", reply_markup=cancel_only_kb())
        return

    if data.startswith("edit:photo:"):
        p_id = int(data.split(":")[2])
        auth_states[user_id] = {"step": "WAIT_PROJECT_PHOTO", "payload": p_id}
        await callback.message.reply("🖼 **Надішли нове фото:**", reply_markup=cancel_only_kb())
        return

    if data.startswith("tmpl:save_as:"):
        p_id = int(data.split(":")[2])
        folder = db.get_folder_by_id(p_id, user_id=user_id)
        if not folder or not folder[3]:
            await callback.answer("❌ Немає тексту для збереження!", show_alert=True)
            return

        auth_states[user_id] = {
            "step": "WAIT_TEMPLATE_NAME",
            "target_p_id": p_id,
            "payload": {"text": folder[3], "photo": folder[4]},
            "interface_id": callback.message.id,
        }

        text = "💾 **Збереження шаблону**\n\nНапиши назву для цього шаблону:"
        try:
            if callback.message.photo:
                await callback.message.edit_caption(text, reply_markup=None)
            else:
                await callback.message.edit_text(text, reply_markup=None)
        except Exception:
            pass
        return

    if data.startswith("tmpl:load_menu:"):
        p_id = int(data.split(":")[2])
        tmpls = db.get_user_templates(user_id)
        if not tmpls:
            await callback.answer("🤷‍♂️ У тебе немає шаблонів.", show_alert=True)
            return

        btns = []
        for t in tmpls:
            btns.append([InlineKeyboardButton(f"📄 {t[1]}", callback_data=f"tmpl:view:{t[0]}:{p_id}")])
        btns.append([InlineKeyboardButton("❌ Скасувати", callback_data=f"tmpl:cancel_load:{p_id}")])

        await callback.message.edit_reply_markup(InlineKeyboardMarkup(btns))
        await callback.answer("")
        return

    if data.startswith("proj:chats:"):
        _, _, p_id, page = data.split(":")
        p_id, page = int(p_id), int(page)

        # Якщо натиснули з дашборду (інтерфейс), відкриваємо окреме повідомлення-список
        if auth_states.get(user_id, {}).get("interface_id") == callback.message.id:
            total = db.count_chats(p_id, user_id=user_id)
            chats = db.get_chats_page(p_id, page, user_id=user_id)
            await callback.message.reply(
                f"📋 **Список груп (P{p_id}):** {total}",
                reply_markup=chats_page_kb(p_id, page, chats, total),
            )
            await callback.answer("📋")
            return

        # Інакше (картка групи / список) — робимо чистий edit
        await show_chats_page(user_id, p_id, page, callback.message.id, select_mode=False)
        return

    if data.startswith("proj:settings:"):
        await callback.answer("⚙️ Скоро", show_alert=True)
        return

    if data.startswith("tmpl:cancel_load:"):
        p_id = int(data.split(":")[2])
        await callback.message.edit_reply_markup(edit_mode_kb(p_id))
        await callback.answer("Скасовано")
        return

    if data.startswith("proj:edit_content:"):
        p_id = int(data.split(":")[2])

        folder = db.get_folder_by_id(p_id, user_id=user_id)
        if not folder:
            await callback.answer("❌ Проєкт не знайдено", show_alert=True)
            return

        current_text = folder[3] if folder[3] else "*(Текст відсутній)*"
        info_header = "✏️ **РЕЖИМ РЕДАГУВАННЯ**\n👇 Ось твій поточний пост:\n▬▬▬▬▬▬▬▬▬▬▬\n"
        full_text = f"{info_header}{current_text}\n\n▬▬▬▬▬▬▬▬▬▬▬\n👉 **Надішли новий текст або фото, щоб змінити.**"

        auth_states[user_id] = {"step": "WAIT_ANY_CONTENT", "payload": p_id}

        try:
            await callback.message.delete()
        except Exception:
            pass

        msg = None
        if folder[4]:
            try:
                msg = await admin_app.send_photo(
                    user_id,
                    folder[4],
                    caption=full_text,
                    reply_markup=edit_mode_kb(p_id),
                )
            except Exception:
                pass

        if not msg:
            msg = await admin_app.send_message(user_id, full_text, reply_markup=edit_mode_kb(p_id))

        auth_states[user_id]["interface_id"] = msg.id
        return

    if data.startswith("proj:open:"):
        p_id = int(data.split(":")[2])
        auth_states.setdefault(user_id, {}).pop("step", None)
        await open_project_view(user_id, p_id)
        return

    if data.startswith("proj:menu:"):
        p_id = int(data.split(":")[2])
        auth_states.setdefault(user_id, {}).pop("step", None)
        await open_project_view(user_id, p_id)
        return

    if data.startswith("proj:search:"):
        p_id = int(data.split(":")[2])
        auth_states[user_id] = {"step": "WAIT_SEARCH_QUERY", "payload": p_id, "interface_id": callback.message.id}
        await callback.message.reply("🔎 Що шукаємо?", reply_markup=cancel_only_kb())
        return

    if data.startswith("proj:workers:"):
        p_id = int(data.split(":")[2])
        text = (
            "👥 **Керування воркерами проєкту**\n\n"
            "🔘 Натискай по акаунту, щоб циклічно перемикати:\n"
            "❌ Вимкнено -> ✅ Основа -> 🟠 Резерв -> ❌ Вимкнено"
        )
        await callback.message.edit_text(text, reply_markup=get_project_workers_kb(user_id, p_id))
        return

    if data.startswith("proj:w_cycle:"):
        parts = data.split(":")
        p_id, phone = int(parts[2]), parts[3]

        folder_workers = [w[0] for w in db.get_folder_accounts(p_id)]
        row = db.cursor.execute(
            "SELECT role FROM accounts WHERE phone=? AND user_id=?",
            (phone, user_id),
        ).fetchone()
        current_role = row[0] if row else "core"

        if phone not in folder_workers:
            db.bind_account_to_folder(p_id, phone, user_id=user_id)
            db.cursor.execute("UPDATE accounts SET role='core' WHERE phone=? AND user_id=?", (phone, user_id))
            res = "🟢 Тепер Основа"
        elif current_role == "core":
            db.cursor.execute("UPDATE accounts SET role='reserve' WHERE phone=? AND user_id=?", (phone, user_id))
            res = "🟠 Тепер Резерв"
        else:
            db.unbind_account_from_folder(p_id, phone, user_id=user_id)
            res = "❌ Вимкнено"

        db.commit_safe()
        await callback.answer(res)
        try:
            await callback.message.edit_reply_markup(get_project_workers_kb(user_id, p_id))
        except MessageNotModified:
            pass
        return

    if data.startswith("tmpl:apply:"):
        _, _, t_id, p_id = data.split(":")
        t_id, p_id = int(t_id), int(p_id)

        tmpl = db.get_template(t_id, user_id=user_id)
        if tmpl:
            db.update_folder_content(p_id, text=tmpl[3], photo=tmpl[4], user_id=user_id)
            await callback.answer("✅ Шаблон застосовано!")
            await open_project_view(user_id, p_id)
        return

    if data.startswith("tmpl:view:"):
        parts = data.split(":")
        t_id = int(parts[2])
        p_id = int(parts[3]) if len(parts) > 3 else 0
        tmpl = db.get_template(t_id, user_id=user_id)
        if not tmpl:
            await callback.answer("❌ Шаблон не знайдено", show_alert=True)
            return
        text = tmpl[3] or "(без тексту)"
        kb = InlineKeyboardMarkup(
            [
                [InlineKeyboardButton("✅ Застосувати", callback_data=f"tmpl:apply:{t_id}:{p_id}")],
                [InlineKeyboardButton("🗑 Видалити", callback_data=f"tmpl:del:{t_id}:{p_id}")],
                [InlineKeyboardButton("🔙 Закрити", callback_data="close_list")],
            ]
        )
        await callback.message.edit_text(f"📄 **{tmpl[2]}**\n\n{text}", reply_markup=kb)
        return

    if data.startswith("tmpl:del:"):
        parts = data.split(":")
        t_id = int(parts[2])
        p_id = int(parts[3])

        try:
            db.delete_template(t_id, user_id=user_id)
        except Exception:
            pass

        await callback.answer("🗑 Шаблон успішно видалено!")

        tmpls = db.get_user_templates(user_id)
        if not tmpls:
            await callback.message.edit_text(
                "🤷‍♂️ У тебе більше немає шаблонів.",
                reply_markup=edit_mode_kb(p_id),
            )
            return

        btns = []
        for t in tmpls:
            btns.append([InlineKeyboardButton(f"📄 {t[1]}", callback_data=f"tmpl:view:{t[0]}:{p_id}")])
        btns.append([InlineKeyboardButton("❌ Скасувати", callback_data=f"tmpl:cancel_load:{p_id}")])

        await callback.message.edit_text(
            "📂 **Обери шаблон:**",
            reply_markup=InlineKeyboardMarkup(btns),
        )
        return

    if data == "tmpl:create":
        await callback.answer("Створи шаблон у проєкті через '💾 Зберегти як шаблон'", show_alert=True)
        return

    if data.startswith("proj:force_join:"):
        p_id = int(data.split(":")[2])

        all_chats = db.cursor.execute(
            "SELECT title, link FROM folder_chats WHERE folder_id = ?",
            (p_id,),
        ).fetchall()

        if not all_chats:
            await callback.answer("❌ У проекті немає груп!", show_alert=True)
            return

        await callback.answer("🚀 Запускаю вступ...")

        queue_to_join = []
        for title, link in all_chats:
            queue_to_join.append((title, link))

        total = len(queue_to_join)

        status_msg = await admin_app.send_message(
            user_id,
            f"🚀 **Примусовий вступ (P{p_id})**\n"
            f"📂 Груп у базі: {total}\n"
            f"⏳ Ініціалізація...",
        )

        asyncio.create_task(
            run_mass_joiner(user_id, p_id, queue_to_join, status_msg, f"🚀 **Примусовий вступ P{p_id}**")
        )
        return

    if data.startswith("proj:run:"):
        p_id = int(data.split(":")[2])

        if p_id in project_tasks and not project_tasks[p_id].done():
            await callback.answer("⚠️ Цей проєкт вже працює!", show_alert=True)
            await callback.message.edit_reply_markup(project_dashboard_kb(p_id, is_running=True))
            return

        db.set_engine_desired_state(user_id, p_id, "group", 1)
        db.execute_write("UPDATE folder_chats SET next_run_time = 0 WHERE folder_id = ?", (p_id,))

        task = asyncio.create_task(run_targeted_engine(user_id, p_id))
        project_tasks[p_id] = task

        await callback.message.edit_reply_markup(project_dashboard_kb(p_id, is_running=True))
        await callback.answer("🚀 Таймери скинуто! Запуск...")
        return

    if data.startswith("proj:force_due:"):
        p_id = int(data.split(":")[2])
        now_i = int(time.time())
        try:
            db.execute_write(
                "UPDATE folder_chats SET next_run_time = ? WHERE folder_id = ?",
                (now_i, p_id),
            )
        except Exception:
            pass

        is_running = (p_id in project_tasks and not project_tasks[p_id].done())
        try:
            await callback.message.edit_reply_markup(project_dashboard_kb(p_id, is_running=is_running))
        except Exception:
            pass
        await callback.answer("⚡️ Готово! Чати виставлено на зараз.")
        return

    if data.startswith("proj:stop:"):
        p_id = int(data.split(":")[2])
        db.set_engine_desired_state(user_id, p_id, "group", 0)

        if p_id in project_tasks:
            task = project_tasks[p_id]
            task.cancel()
            del project_tasks[p_id]
            db.mark_engine_stopped(user_id, p_id, "group", run_token=None, reason="manual_stop")
            await callback.answer("🛑 Процес зупинено.")
        else:
            db.mark_engine_stopped(user_id, p_id, "group", run_token=None, reason="manual_stop")
            await callback.answer("⚠️ Процес не знайдено (вже стоїть).")

        await callback.message.edit_reply_markup(project_dashboard_kb(p_id, is_running=False))
        return
    
    if data == "close_list":
        await callback.message.delete()
        return

    if data == "noop":
        try:
            await callback.answer()
        except Exception:
            pass
        return

    # --- МАСОВЕ ВИДАЛЕННЯ (ЛОГІКА) ---
    if data.startswith("chat:mode:select:"):
        _, _, _, p_id, page = data.split(":")
        p_id, page = int(p_id), int(page)

        auth_states.setdefault(user_id, {})["selected_chats"] = set()
        await show_chats_page(user_id, p_id, page, callback.message.id, select_mode=True)
        return

    if data.startswith("chat:toggle:"):
        _, _, c_id, p_id, page = data.split(":")
        c_id, p_id, page = int(c_id), int(p_id), int(page)

        selected = auth_states.setdefault(user_id, {}).get("selected_chats", set())
        if c_id in selected:
            selected.remove(c_id)
        else:
            selected.add(c_id)
        auth_states[user_id]["selected_chats"] = selected

        await show_chats_page(user_id, p_id, page, callback.message.id, select_mode=True)
        return

    if data.startswith("chat:mode:delete_selected:"):
        _, _, _, p_id, page = data.split(":")
        p_id, page = int(p_id), int(page)

        selected = auth_states.setdefault(user_id, {}).get("selected_chats", set())
        if not selected:
            await callback.answer("❌ Нічого не вибрано!")
            return

        ids_list = list(selected)
        placeholders = ",".join(["?"] * len(ids_list))
        db.cursor.execute(
            f"""DELETE FROM folder_chats
                WHERE folder_id = ?
                  AND id IN ({placeholders})
                  AND folder_id IN (SELECT id FROM folders WHERE user_id = ?)""",
            (p_id, *ids_list, user_id),
        )
        db.commit_safe()

        auth_states[user_id]["selected_chats"] = set()
        await callback.answer(f"🗑 Видалено {len(ids_list)} груп!")

        await show_chats_page(user_id, p_id, page, callback.message.id, select_mode=False)
        return

    if data.startswith("chat:mode:cancel:"):
        _, _, _, p_id, page = data.split(":")
        auth_states.setdefault(user_id, {}).pop("selected_chats", None)
        await show_chats_page(user_id, int(p_id), int(page), callback.message.id, select_mode=False)
        return

    if data.startswith("proj:add_chat_input:"):
        p_id = int(data.split(":")[2])
        auth_states[user_id] = {"step": "WAIT_CHAT_LINK", "payload": p_id, "interface_id": callback.message.id}
        await callback.message.edit_text(
            "✍️ **Додавання груп(и)**\n\nНадішли посилання (наприклад `@group` або `https://t.me/...`).\nМожна вставити список через новий рядок або кому:",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🔙 Скасувати", callback_data=f"proj:chats:{p_id}:1")]]
            ),
        )
        return

    if data.startswith("page:"):
        _, f_id, page = data.split(":")
        f_id, page = int(f_id), int(page)
        select_mode = bool(auth_states.get(user_id, {}).get("selected_chats"))
        await show_chats_page(user_id, f_id, page, callback.message.id, select_mode=select_mode)
        return

    if data.startswith("select_chat:"):
        parts = data.split(":")
        c_id = int(parts[1])
        p_id = int(parts[2]) if len(parts) > 2 else None
        page = int(parts[3]) if len(parts) > 3 else 1

        chat = db.get_chat_by_id(c_id, user_id=user_id)
        if chat:
            p_id = chat[1]
            link = chat[3]
            is_spec = chat[6]
            timer = chat[8]

            await callback.message.edit_text(
                f"📌 **Група:** {chat[2]}\n🔗 Лінк: {link}\n👥 Учасників: {chat[4]}\n\n👇 Налаштування для цієї групи:",
                reply_markup=chat_actions_kb(c_id, link, p_id, page, is_spec, timer),
            )
        return

    if data.startswith("chat:set_timer:"):
        parts = data.split(":")
        c_id, p_id, page = int(parts[2]), int(parts[3]), int(parts[4])

        auth_states[user_id] = {
            "step": "WAIT_CHAT_TIMER",
            "payload": c_id,
            "target_p_id": p_id,
            "target_page": page,
            "interface_id": callback.message.id,
        }

        await callback.message.edit_text(
            "⏱ **Налаштування Таймера**\n\nВведи інтервал у секундах (наприклад: `900` для 15 хвилин).\nНадішли `0`, щоб скинути на стандартний.",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🔙 Скасувати", callback_data=f"select_chat:{c_id}:{p_id}:{page}")]]
            ),
        )
        return

    if data.startswith("chat:set_spec:"):
        parts = data.split(":")
        c_id, p_id, page = int(parts[2]), int(parts[3]), int(parts[4])

        auth_states[user_id] = {
            "step": "WAIT_CHAT_SPECIAL",
            "payload": c_id,
            "target_p_id": p_id,
            "target_page": page,
            "interface_id": callback.message.id,
        }

        await callback.message.edit_text(
            "📝 **Спеціальний Пост**\n\nНадішли текст (можна з фото), який буде відправлятись ТІЛЬКИ в цю групу.\nНадішли `OFF`, щоб вимкнути спец. режим.",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🔙 Скасувати", callback_data=f"select_chat:{c_id}:{p_id}:{page}")]]
            ),
        )
        return

    if data.startswith("chat:del:"):
        parts = data.split(":")
        c_id, p_id, page = int(parts[2]), int(parts[3]), int(parts[4])

        db.cursor.execute(
            "DELETE FROM folder_chats WHERE id=? AND folder_id IN (SELECT id FROM folders WHERE user_id=?)",
            (c_id, user_id),
        )
        db.commit_safe()

        await callback.answer("🗑 Видалено!")

        chats = db.get_chats_page(p_id, page, user_id=user_id)
        total = db.count_chats(p_id, user_id=user_id)
        try:
            await callback.message.edit_text(
                f"📋 **Список груп (P{p_id}):** {total}",
                reply_markup=chats_page_kb(p_id, page, chats, total),
            )
        except Exception:
            pass
        return

    if data.startswith("reset_chat:"):
        c_id = int(data.split(":")[1])
        db.reset_to_general(c_id)
        chat = db.get_chat_by_id(c_id, user_id=user_id)
        await callback.message.edit_text(f"⚙️ {chat[2]}\nРежим: 📢 Загальний", reply_markup=chat_settings_kb(c_id, 0))
        return

    if data.startswith("set_msg:"):
        c_id = int(data.split(":")[1])
        auth_states[user_id] = {"step": "WAIT_SPECIAL_CONTENT", "target_chat_db_id": c_id}
        await callback.message.delete()
        await refresh_interface(user_id, "✍️ Перешли спец-пост:", cancel_only_kb())
        return

    if data.startswith("set_timer:"):
        c_id = int(data.split(":")[1])
        auth_states[user_id] = {"step": "WAIT_TIMER_INPUT", "target_chat_db_id": c_id}
        await callback.message.delete()
        await refresh_interface(user_id, "⏱ Годин (напр 1):", cancel_only_kb())
        return

# --- LOGIC FUNCTIONS ---

async def start_qr_login_inline(client, message, user_id, state):
    # 1. Примусово чистимо старий текстовий інтерфейс
    if auth_states[user_id].get("interface_id"):
        try: await admin_app.delete_messages(user_id, auth_states[user_id]["interface_id"])
        except: pass

    sess = f"qr_{user_id}_{os.urandom(4).hex()}"
    ensure_dir(get_user_sessions_dir(user_id))
    
    dev_conf = get_device_config("")
    worker = Client(
        name=sess,
        api_id=TDESKTOP_API_ID,
        api_hash=TDESKTOP_API_HASH,
        workdir=get_user_sessions_dir(user_id),
        device_model=dev_conf["model"],
        system_version=dev_conf["system"],
        app_version=dev_conf["app"],
    )
    await worker.connect()
    
    token = await worker.invoke(ExportLoginToken(api_id=TDESKTOP_API_ID, api_hash=TDESKTOP_API_HASH, except_ids=[]))
    url = f"tg://login?token={base64.urlsafe_b64encode(token.token).decode().rstrip('=')}"
    
    qr = qrcode.make(url); bio = io.BytesIO(); qr.save(bio); bio.seek(0)
    
    auth_states[user_id]["client"] = worker
    state["temp_session_name"] = sess
    
    # 2. Надсилаємо ФОТО (QR) як новий інтерфейс
    # Використовуємо звичайний send_photo, бо edit_message_media складніший
    msg = await admin_app.send_photo(
        user_id, 
        bio, 
        caption="📸 **Скануй QR код!**\nНалаштування -> Пристрої -> Під'єднати", 
        reply_markup=qr_check_menu()
    )
    auth_states[user_id]["interface_id"] = msg.id

async def finalize_login_inline(user_id, worker):
    """Alias for finalize_login but better integration with refresh interface"""
    try:
        me = await worker.get_me()
        phone = me.phone_number.replace('+', '')
        final = f"session_{user_id}_{phone}"
        await worker.disconnect()
        
        try:
            old_path = os.path.join(get_user_sessions_dir(user_id), f"{worker.name}.session")
            new_path = os.path.join(get_user_sessions_dir(user_id), f"{final}.session")
            if os.path.exists(old_path) and old_path != new_path:
                try:
                    shutil.move(old_path, new_path)
                except Exception:
                    pass
        except Exception:
            pass
        
        user_name = me.first_name or me.username or "Unknown"
        db.add_account(
            user_id,
            f"+{phone}",
            final,
            TDESKTOP_API_ID,
            TDESKTOP_API_HASH,
            f"@{me.username}",
            name=user_name,
            tg_id=getattr(me, "id", None),
        )
        
        cleanup_state(user_id)
        await refresh_interface(user_id, f"✅ **{me.first_name}** успішно додано!", main_menu_kb(user_id))
    except Exception as e:
        cleanup_state(user_id)
        await refresh_interface(user_id, f"❌ Err: {e}", main_menu_kb(user_id))

async def show_chats_page(user_id, p_id, page, msg_id, select_mode=False):
    total = db.count_chats(p_id, user_id=user_id)
    total_pages = ((total - 1) // 10) + 1 if total else 1
    if page < 1:
        page = 1
    if page > total_pages:
        page = total_pages

    chats = db.get_chats_page(p_id, page, user_id=user_id)
    selected = auth_states.get(user_id, {}).get("selected_chats", set()) if select_mode else set()
    text = f"📋 **Список груп (P{p_id})**: {total}"
    markup = chats_page_kb(p_id, page, chats, total, select_mode=select_mode, selected_ids=selected)

    try:
        await admin_app.edit_message_text(
            chat_id=user_id,
            message_id=msg_id,
            text=text,
            reply_markup=markup,
        )
        return
    except Exception:
        pass

    try:
        msg = await admin_app.send_message(user_id, text, reply_markup=markup)
        auth_states.setdefault(user_id, {})["interface_id"] = msg.id
    except Exception:
        pass

async def run_targeted_engine(user_id, p_id):
    # Producer-Consumer: один shared queue для всіх воркерів
    queue: asyncio.Queue = asyncio.Queue(maxsize=2000)
    stop_event = asyncio.Event()

    run_token = os.urandom(8).hex()
    engine_exit_reason = "normal_exit"
    engine_error_text = None
    engine_log_target = None
    engine_precheck_hint = None
    inflight_chat_ids: set[int] = set()
    project_chat_count = 0
    our_worker_ids: set[int] = set()

    try:
        db.mark_engine_starting(user_id, p_id, "group", run_token)
    except Exception:
        pass

    async def worker_consumer(phone, folder, forward_ref, join_mode):
        sess = f"session_{user_id}_{phone.replace('+', '')}"
        lock = get_session_lock(sess)
        if lock.locked():
            return
        lock_info = try_acquire_worker_lock(user_id, phone)
        if lock_info is False:
            set_worker_status(phone, "⛔️ Зайнятий іншим користувачем")
            return

        try:
            async with lock:
                proxy_config = None
                try:
                    raw_proxy = db.get_proxy(phone, user_id=user_id)
                    proxy_config = format_pyrogram_proxy(raw_proxy)
                except Exception:
                    proxy_config = None

                dev_conf = get_device_config(phone)
                worker = Client(
                    name=sess,
                    workdir=get_user_sessions_dir(user_id),
                    api_id=TDESKTOP_API_ID,
                    api_hash=TDESKTOP_API_HASH,
                    no_updates=True,
                    proxy=proxy_config,
                    device_model=dev_conf["model"],
                    system_version=dev_conf["system"],
                    app_version=dev_conf["app"],
                )

                # preload local matrix (reduces DB I/O)
                local_matrix = {}
                try:
                    account_id = db.get_account_id(user_id, phone)
                    if account_id:
                        rows = db.execute_read_all(
                            "SELECT chat_id, status, timeout_until FROM worker_chat_status WHERE account_id=?",
                            (account_id,),
                        )
                        for r in rows or []:
                            local_matrix[int(r[0])] = (r[1], int(r[2] or 0))
                except Exception:
                    local_matrix = {}

                try:
                    set_worker_status(phone, "🔄 Підключення...")
                    await worker.connect()
                    my_user = await worker.get_me()
                    welcome_clicked_cache = set()
                    worker_username = ""
                    try:
                        u_row = db.execute_read_one(
                            "SELECT username FROM accounts WHERE user_id=? AND phone=? LIMIT 1",
                            (user_id, phone),
                        )
                        worker_username = ((u_row[0] if u_row else "") or "").strip()
                        if worker_username and not worker_username.startswith("@"):
                            worker_username = f"@{worker_username}"
                    except Exception:
                        worker_username = ""

                    base_text = folder[3]
                    photo = folder[4]

                    sent_by_worker = 0
                    next_break_at = random.randint(5, 10)
                    forbidden_streak = 0
                    FORBIDDEN_STREAK_LIMIT = 6
                    subscribe_gate_tried = set()

                    def _extract_channel_usernames(blob: str):
                        try:
                            if not blob:
                                return []
                            found = re.findall(r"@([A-Za-z0-9_]{4,32})", str(blob))
                            out = []
                            seen = set()
                            for u in found:
                                u2 = u.strip("@").strip()
                                if not u2:
                                    continue
                                k = u2.lower()
                                if k in seen:
                                    continue
                                seen.add(k)
                                out.append(u2)
                            return out
                        except Exception:
                            return []

                    async def _try_subscribe_gate(c_id: int, send_target, err_blob: str = "") -> bool:
                        if c_id in subscribe_gate_tried:
                            return False
                        subscribe_gate_tried.add(c_id)
    
                        candidates = []
                        candidates.extend(_extract_channel_usernames(err_blob))
                        try:
                            async for m in worker.get_chat_history(send_target, limit=20):
                                candidates.extend(_extract_channel_usernames(getattr(m, "text", "") or ""))
                                candidates.extend(_extract_channel_usernames(getattr(m, "caption", "") or ""))
                        except Exception:
                            pass
    
                        # de-dupe preserve order
                        uniq = []
                        seen = set()
                        for u in candidates:
                            k = (u or "").lower().strip()
                            if not k or k in seen:
                                continue
                            seen.add(k)
                            uniq.append(u)
    
                        for ch in uniq[:5]:
                            try:
                                set_worker_status(phone, f"➕ Підписка: @{ch[:15]}")
                                await worker.join_chat(ch)
                                await asyncio.sleep(random.uniform(3, 6))
                                return True
                            except Exception:
                                continue
                        return False
    
                    while monitor_state.get("active", True) and not stop_event.is_set():
                        limited, limit_type, wait_s, hour_cap, hour_used, limited_until = is_worker_rate_limited(
                            user_id, phone
                        )
                        w_key = _worker_key(user_id, phone)
                        risk_points = [
                            t
                            for t in worker_risk_window.get(w_key, [])
                            if int(time.time()) - int(t) <= int(WORKER_RISK_WINDOW_SEC)
                        ]
                        worker_risk_window[w_key] = risk_points
                        daily_row = db.execute_read_one(
                            "SELECT COALESCE(daily_sent_count,0) FROM accounts WHERE user_id=? AND phone=?",
                            (user_id, phone),
                        )
                        daily_used = int(daily_row[0] or 0) if daily_row else 0
                        monitor_state["worker_limits"][phone] = {
                            "hour_cap": int(hour_cap),
                            "hour_left": max(0, int(hour_cap) - int(hour_used)),
                            "daily_cap": int(WORKER_DAILY_CAP),
                            "daily_left": max(0, int(WORKER_DAILY_CAP) - int(daily_used)),
                            "risk_count": len(risk_points),
                        }
                        if limited:
                            db.execute_write(
                                "UPDATE accounts SET next_action_time=? WHERE user_id=? AND phone=?",
                                (int(limited_until), user_id, phone),
                            )
                            set_worker_status(phone, f"⏳ Ліміт {limit_type}: {wait_s}s")
                            await asyncio.sleep(min(max(3, int(wait_s)), 30))
                            continue

                        current_chat_id = None
                        try:
                            item = await asyncio.wait_for(queue.get(), timeout=2)
                            current_chat_id = int(item.get("id") or 0)
                        except asyncio.TimeoutError:
                            continue
    
                        try:
                            c_id = int(item["id"])
                            c_title = item.get("title") or ""
                            c_link = item.get("link") or ""
                            tg_id = item.get("tg_id")
    
                            now_i = int(time.time())
    
                            # local matrix check (fast)
                            try:
                                w_status, w_until = local_matrix.get(c_id, (None, 0))
                                if w_status in ("banned", "mute"):
                                    if int(w_until or 0) == 0 or int(w_until or 0) > now_i:
                                        continue
                            except Exception:
                                pass
    
                            set_worker_status(phone, f"✈️ Відправка: `{c_title[:15]}`")
    
                            clean_link = c_link
                            if clean_link and "joinchat" not in clean_link and "t.me/+" not in clean_link:
                                clean_link = (
                                    clean_link.replace("https://t.me/", "")
                                    .replace("@", "")
                                    .strip()
                                    .split("/")[0]
                                )
    
                            target = int(tg_id) if tg_id else (c_link or clean_link)
    
                            def _mix_text(src: str) -> str:
                                if not src:
                                    return ""
                                spun = parse_spintax(src)
                                try:
                                    return safe_mix_homoglyphs(spun, 0.3)
                                except Exception:
                                    try:
                                        return mix_homoglyphs(spun, probability=0.3)
                                    except Exception:
                                        return spun
    
                            final_text = ""
                            if not forward_ref:
                                final_text = _mix_text(base_text or "")
    
                            async def _send_once(send_target):
                                if forward_ref:
                                    from_chat, msg_id_s = forward_ref.split(":", 1)
                                    source_peer = int(from_chat) if from_chat.lstrip("-").isdigit() else from_chat
                                    res = await worker.forward_messages(send_target, source_peer, int(msg_id_s))
                                    return res
                                elif photo:
                                    send_photo_obj = await prepare_unique_photo_payload(worker, photo)
                                    if final_text:
                                        return await worker.send_photo(send_target, send_photo_obj, caption=final_text)
                                    else:
                                        return await worker.send_photo(send_target, send_photo_obj)
                                elif final_text:
                                    return await worker.send_message(send_target, final_text)
                                return None

                            # Anti-ladder: якщо останнє повідомлення наше/воркера, пропускаємо чат
                            try:
                                skip_chat = False
                                async for last_msg in worker.get_chat_history(target, limit=1):
                                    sender = getattr(last_msg, "from_user", None)
                                    sender_id = int(getattr(sender, "id", 0) or 0)
                                    if sender_id and sender_id in our_worker_ids:
                                        backoff = compute_skip_backoff()
                                        db.execute_write(
                                            "UPDATE folder_chats SET next_run_time=? WHERE id=?",
                                            (int(time.time()) + int(backoff), int(c_id)),
                                        )
                                        monitor_state["stats"]["skipped_own_last_msg"] += 1
                                        set_worker_status(phone, f"🪜 Skip-own: +{int(backoff/3600)}h")
                                        skip_chat = True
                                    break
                                if skip_chat:
                                    await asyncio.sleep(random.randint(1, 3))
                                    continue
                            except Exception:
                                pass
    
                            # TRUST, BUT VERIFY:
                            # 1) if tg_id exists -> try sending directly (no get_chat)
                            # 2) on CHAT_WRITE_FORBIDDEN/NOT_PARTICIPANT -> join + retry
                            sent_ok = False
                            sent_res = None
                            try:
                                sent_res = await _send_once(target)
                                sent_ok = sent_res is not None
                            except Exception as e:
                                err = str(e).upper()
    
                                # If cached tg_id is stale
                                if "PEER_ID_INVALID" in err or "CHANNEL_INVALID" in err:
                                    try:
                                        chat_obj = await worker.get_chat(clean_link)
                                        target = chat_obj.id
                                        db.execute_write(
                                            "UPDATE folder_chats SET tg_id=?, chat_id=? WHERE id=?",
                                            (int(target), int(target), int(c_id)),
                                        )
                                        sent_res = await _send_once(target)
                                        sent_ok = sent_res is not None
                                    except Exception:
                                        try:
                                            db.mark_chat_global(c_id, "dead_link")
                                        except Exception:
                                            pass
                                        await asyncio.sleep(random.uniform(1, 2))
                                        continue
    
                                elif "CHAT_WRITE_FORBIDDEN" in err or "NOT_PARTICIPANT" in err:
                                    # Subscribe-gate: інколи щоб писати в чат потрібно підписатися на канал
                                    try:
                                        ok_sub = await _try_subscribe_gate(c_id, target, str(e))
                                        if ok_sub:
                                            try:
                                                sent_res = await _send_once(target)
                                                sent_ok = sent_res is not None
                                            except Exception:
                                                sent_ok = False
                                            if sent_ok:
                                                pass
                                            else:
                                                raise
                                    except Exception:
                                        pass
    
                                    if sent_ok:
                                        # успішно після subscribe-gate
                                        pass
                                    else:
                                        if not join_mode:
                                            try:
                                                db.mark_worker_chat_status(phone, c_id, "banned", user_id=user_id)
                                                local_matrix[c_id] = ("banned", 0)
                                            except Exception:
                                                pass
                                            forbidden_streak += 1
                                            await asyncio.sleep(random.uniform(1, 2))
                                            continue
    
                                    # attempt join then retry send
                                    try:
                                        set_worker_status(phone, f"🚪 До-вступ: `{c_title[:10]}`")
                                        await worker.join_chat(clean_link)
                                        await asyncio.sleep(random.uniform(5, 10))
                                        sent_res = await _send_once(target)
                                        sent_ok = sent_res is not None
                                    except FloodWait as fw:
                                        try:
                                            db.execute_write(
                                                "UPDATE accounts SET next_action_time=? WHERE phone=? AND user_id=?",
                                                (int(time.time()) + int(fw.value), phone, user_id),
                                            )
                                        except Exception:
                                            pass
                                        tr, rc, cool = register_risky_error(user_id, phone, "FLOOD_WAIT")
                                        if tr:
                                            set_worker_status(phone, f"🟡 Risk-budget: {cool}s")
                                        set_worker_status(phone, f"🟡 FloodWait {fw.value}s")
                                        continue
                                    except Exception as e2:
                                        err2 = str(e2).upper()
                                        if "CHAT_WRITE_FORBIDDEN" in err2 or "BANNED_IN_CHAT" in err2:
                                            # Subscribe-gate fallback: спробувати підписатися на канал з вимоги
                                            try:
                                                ok_sub = await _try_subscribe_gate(c_id, target, str(e2))
                                                if ok_sub:
                                                    try:
                                                        sent_res = await _send_once(target)
                                                        sent_ok = sent_res is not None
                                                    except Exception:
                                                        sent_ok = False
                                                    if sent_ok:
                                                        pass
                                            except Exception:
                                                pass
    
                                            if sent_ok:
                                                pass
                                            else:
                                                try:
                                                    db.mark_worker_chat_status(phone, c_id, "banned", user_id=user_id)
                                                    local_matrix[c_id] = ("banned", 0)
                                                except Exception:
                                                    pass
                                                forbidden_streak += 1
                                        elif "CHAT_RESTRICTED" in err2 or "RESTRICTED" in err2:
                                            try:
                                                until = int(time.time()) + 86400
                                                db.mark_worker_chat_status(phone, c_id, "mute", until, user_id=user_id)
                                                local_matrix[c_id] = ("mute", until)
                                            except Exception:
                                                pass
                                        elif "SLOWMODE_WAIT" in err2:
                                            wait = getattr(e2, "value", 3600)
                                            try:
                                                db.mark_chat_global(c_id, "slow_mode", int(time.time()) + int(wait))
                                            except Exception:
                                                pass
                                        elif "PAYMENT_REQUIRED" in err2 or "PREMIUM_ACCOUNT_REQUIRED" in err2:
                                            try:
                                                db.mark_chat_global(c_id, "premium_only")
                                            except Exception:
                                                pass
                                        elif "PEER_ID_INVALID" in err2 or "CHAT_ADMIN_REQUIRED" in err2:
                                            try:
                                                db.mark_chat_global(c_id, "dead_link")
                                            except Exception:
                                                pass
    
                                        monitor_state["stats"]["errors"] += 1
                                        tr, rc, cool = register_risky_error(user_id, phone, err2)
                                        if tr:
                                            set_worker_status(phone, f"🟡 Risk-budget: {cool}s")
                                            continue
                                        await asyncio.sleep(random.uniform(1, 2))
                                        continue
                                else:
                                    # other errors -> matrix
                                    if "CHAT_RESTRICTED" in err or "RESTRICTED" in err:
                                        try:
                                            until = int(time.time()) + 86400
                                            db.mark_worker_chat_status(phone, c_id, "mute", until, user_id=user_id)
                                            local_matrix[c_id] = ("mute", until)
                                        except Exception:
                                            pass
                                    elif "SLOWMODE_WAIT" in err:
                                        wait = getattr(e, "value", 3600)
                                        try:
                                            db.mark_chat_global(c_id, "slow_mode", int(time.time()) + int(wait))
                                        except Exception:
                                            pass
                                    elif "PAYMENT_REQUIRED" in err or "PREMIUM_ACCOUNT_REQUIRED" in err:
                                        try:
                                            db.mark_chat_global(c_id, "premium_only")
                                        except Exception:
                                            pass
                                    elif "PEER_ID_INVALID" in err or "CHAT_ADMIN_REQUIRED" in err:
                                        try:
                                            db.mark_chat_global(c_id, "dead_link")
                                        except Exception:
                                            pass
    
                                    monitor_state["stats"]["errors"] += 1
                                    tr, rc, cool = register_risky_error(user_id, phone, err)
                                    if tr:
                                        set_worker_status(phone, f"🟡 Risk-budget: {cool}s")
                                        continue
                                    await asyncio.sleep(random.uniform(1, 2))
                                    continue
    
                            if sent_ok:
                                monitor_state["stats"]["sent"] += 1
                                sent_by_worker += 1
                                forbidden_streak = 0
                                now_send = int(time.time())
                                register_worker_send(user_id, phone, now_send)
                                try:
                                    day_key = int(datetime.datetime.fromtimestamp(now_send).timetuple().tm_yday)
                                    db.execute_write(
                                        """
                                        UPDATE accounts
                                        SET daily_sent_count = COALESCE(daily_sent_count, 0) + 1,
                                            last_reset_day = ?,
                                            last_action_time = ?
                                        WHERE user_id=? AND phone=?
                                        """,
                                        (day_key, now_send, user_id, phone),
                                    )
                                except Exception:
                                    pass
                                try:
                                    db.mark_chat_global(c_id, "active")
                                except Exception:
                                    pass
    
                                try:
                                    log_target = engine_log_target
                                    if log_target:
                                        content_tag = "text"
                                        try:
                                            if forward_ref:
                                                content_tag = "forward"
                                            elif photo:
                                                content_tag = "photo"
                                        except Exception:
                                            content_tag = "text"
    
                                        msg_id_info = "-"
                                        try:
                                            if isinstance(sent_res, list) and sent_res:
                                                msg_id_info = ",".join([str(getattr(x, "id", "?")) for x in sent_res[:5]])
                                            else:
                                                msg_id_info = str(getattr(sent_res, "id", "-"))
                                        except Exception:
                                            msg_id_info = "-"
    
                                        log_text = (
                                            "✅ **Успішна відправка**\n"
                                            f"👤 Воркер: `{phone}` | Username: `{worker_username or '-'}`\n"
                                            f"🎯 Target: `{target}`\n"
                                            f"🆔 MsgID: `{msg_id_info}`\n"
                                            f"📂 Група: `{(c_title or '')[:60]}`\n"
                                            f"🔗 Link: {c_link}\n"
                                            f"🧩 Тип: `{content_tag}`"
                                        )
                                        await admin_app.send_message(
                                            log_target,
                                            log_text,
                                            disable_web_page_preview=True,
                                        )
                                except Exception:
                                    pass
    
                                try:
                                    interval = compute_chat_interval(project_chat_count)
                                    db.execute_write(
                                        "UPDATE folder_chats SET next_run_time=? WHERE id=?",
                                        (int(time.time()) + interval, int(c_id)),
                                    )
                                except Exception:
                                    pass
    
                                set_worker_status(phone, f"✅ Успіх: `{c_title[:15]}`")
    
                                # Warm-up: перші 20 успіхів повільніше
                                if sent_by_worker <= 20:
                                    await asyncio.sleep(random.randint(60, 120))
                                else:
                                    await asyncio.sleep(random.randint(45, 90))
    
                                # Breaks: перекур кожні 5-10 успішних
                                if sent_by_worker > 0 and sent_by_worker % next_break_at == 0:
                                    pause = random.randint(120, 300)
                                    set_worker_status(phone, f"☕️ Перекур: {pause}s")
                                    await asyncio.sleep(pause)
                                    next_break_at = random.randint(5, 10)
    
                            # Якщо занадто багато заборон підряд — воркеру треба "охолонути"
                            if forbidden_streak >= FORBIDDEN_STREAK_LIMIT:
                                try:
                                    backoff = random.randint(600, 1200)
                                    db.execute_write(
                                        "UPDATE accounts SET next_action_time=? WHERE phone=? AND user_id=?",
                                        (int(time.time()) + int(backoff), phone, user_id),
                                    )
                                    set_worker_status(phone, f"🟡 Backoff {backoff}s")
                                except Exception:
                                    pass
                                continue
                        finally:
                            try:
                                queue.task_done()
                            except Exception:
                                pass
                            if current_chat_id:
                                inflight_chat_ids.discard(int(current_chat_id))
                finally:
                    set_worker_status(phone, "🏁 Завершив роботу.")
                    try:
                        if worker.is_connected:
                            await worker.disconnect()
                    except Exception:
                        pass
        finally:
            release_worker_lock(user_id, lock_info)

    async def producer_loop(folder_id, only_workers):
        # avoid spamming the same chat into queue too frequently
        cooldown = {}
        last_hb_tick = 0
        while monitor_state.get("active", True) and not stop_event.is_set():
            now = int(time.time())

            try:
                st = db.get_engine_state(user_id, folder_id, "group")
                desired_running = int(st[3]) if st else 1
                if desired_running == 0:
                    stop_event.set()
                    break
            except Exception:
                pass

            try:
                hb_sec = max(3, int(ENGINE_HEARTBEAT_SEC))
                if (now - int(last_hb_tick)) >= hb_sec:
                    db.touch_engine_heartbeat(user_id, folder_id, "group", run_token)
                    last_hb_tick = now
            except Exception:
                pass

            # get due chats in batches
            try:
                rows = db.execute_read_all(
                    """
                    SELECT id, title, link, tg_id
                    FROM folder_chats
                    WHERE folder_id = ?
                      AND COALESCE(next_run_time, 0) <= ?
                      AND COALESCE(timeout_until, 0) <= ?
                      AND COALESCE(status, 'active') IN ('active', 'slow_mode')
                    ORDER BY COALESCE(next_run_time, 0) ASC, id ASC
                    LIMIT 400
                    """,
                    (folder_id, now, now),
                )
            except Exception:
                rows = []

            monitor_state["stats"]["due_chats"] = len(rows or [])
            pushed = 0
            for r in rows:
                c_id = int(r[0])
                until = cooldown.get(c_id, 0)
                if until and until > now:
                    continue
                if c_id in inflight_chat_ids:
                    continue
                if queue.full():
                    break
                await queue.put({"id": c_id, "title": r[1], "link": r[2], "tg_id": r[3]})
                inflight_chat_ids.add(c_id)
                cooldown[c_id] = now + 10
                pushed += 1

            monitor_state["stats"]["queue_size"] = int(queue.qsize())
            if pushed == 0:
                await asyncio.sleep(random.randint(int(SCHEDULER_IDLE_SLEEP_MIN_SEC), int(SCHEDULER_IDLE_SLEEP_MAX_SEC)))
            else:
                await asyncio.sleep(1)

    # --- СТАРТ МОНІТОРИНГУ ---
    msg = None
    try:
        msg = await admin_app.send_message(user_id, "🚀 **Запуск паралельного двигуна...**")
    except Exception:
        msg = None

    try:
        ok_log = await ensure_log_channel_ready()
        engine_log_target = get_log_target() if ok_log else None
    except Exception:
        engine_log_target = None

    monitor_state["active"] = True
    monitor_state["msg_id"] = msg.id if msg else None
    monitor_state["user_id"] = user_id
    monitor_state["statuses"] = {}
    monitor_state["stats"] = {"sent": 0, "errors": 0}
    monitor_state["stats"]["due_chats"] = 0
    monitor_state["stats"]["queue_size"] = 0
    monitor_state["stats"]["skipped_own_last_msg"] = 0
    monitor_state["stats"]["welcome_detected"] = 0
    monitor_state["stats"]["welcome_clicked"] = 0
    monitor_state["stats"]["welcome_unverified"] = 0
    monitor_state["stats"]["welcome_click_failed"] = 0
    monitor_state["worker_limits"] = {}

    monitor_task = asyncio.create_task(monitor_loop(admin_app)) if msg else None

    worker_tasks = []
    producer_task = None
    try:
        folder = db.get_folder_by_id(p_id, user_id=user_id)
        if not folder:
            engine_exit_reason = "precheck_failed"
            engine_error_text = "Проєкт не знайдено."
            return

        fwd_row = db.execute_read_one("SELECT forward_ref FROM folders WHERE id=? AND user_id=?", (p_id, user_id))
        forward_ref = fwd_row[0] if fwd_row and fwd_row[0] else None

        join_mode = True
        try:
            row = db.execute_read_one(
                "SELECT COALESCE(join_mode, 1) FROM folders WHERE id=? AND user_id=?",
                (p_id, user_id),
            )
            join_mode = bool(int(row[0])) if row else True
        except Exception:
            join_mode = True

        has_content = bool(folder[3] or folder[4] or forward_ref)
        if not has_content:
            engine_exit_reason = "precheck_failed"
            engine_error_text = "Немає контенту для розсилки (текст/фото/forward)."
            return

        folder_workers = [w[0] for w in db.get_folder_accounts_filtered(p_id, only_core=True)]
        if not folder_workers:
            engine_exit_reason = "precheck_failed"
            engine_error_text = "Немає воркерів у проєкті (accounts не прив'язані або не core)."
            return

        now = int(time.time())
        placeholders = ",".join(["?"] * len(folder_workers))
        active_workers = db.execute_read_all(
            f"""
            SELECT phone FROM accounts
            WHERE phone IN ({placeholders})
              AND user_id = ?
              AND status NOT IN ('dead', 'restricted')
              AND COALESCE(next_action_time, 0) <= ?
            """,
            list(folder_workers) + [user_id, now],
        )

        active_workers = [w[0] for w in active_workers]
        if not active_workers:
            engine_exit_reason = "precheck_failed"
            engine_error_text = "Немає доступних воркерів (всі зайняті/обмежені/у floodwait або в backoff)."
            # Best-effort пояснення: коли хоча б один воркер стане доступним.
            try:
                rows = db.execute_read_all(
                    f"""
                    SELECT phone, status, COALESCE(next_action_time, 0)
                    FROM accounts
                    WHERE phone IN ({placeholders})
                      AND user_id = ?
                    """,
                    list(folder_workers) + [user_id],
                )
                soon = []
                for r in rows or []:
                    try:
                        phone = str(r[0] or "")
                        status = str(r[1] or "active")
                        next_ts = int(r[2] or 0)
                    except Exception:
                        continue
                    if next_ts > now:
                        soon.append((next_ts, phone, status))
                soon.sort(key=lambda x: x[0])
                if soon:
                    next_ts, phone, status = soon[0]
                    wait_s = max(0, int(next_ts) - now)
                    engine_precheck_hint = f"Найближчий: `{phone}` ({status}), через ~{wait_s}s."
            except Exception:
                engine_precheck_hint = None
            return

        if int(MAX_ACTIVE_WORKERS) > 0:
            active_workers = active_workers[: int(MAX_ACTIVE_WORKERS)]

        project_chat_count = int(db.count_chats(p_id, user_id=user_id) or 0)
        worker_id_rows = db.execute_read_all(
            "SELECT tg_id FROM accounts WHERE user_id=? AND tg_id IS NOT NULL",
            (user_id,),
        )
        our_worker_ids = set([int(r[0]) for r in (worker_id_rows or []) if r and r[0] is not None])

        try:
            db.mark_engine_running(user_id, p_id, "group", run_token)
        except Exception:
            pass

        producer_task = asyncio.create_task(producer_loop(p_id, active_workers))
        for phone in active_workers:
            worker_tasks.append(asyncio.create_task(worker_consumer(phone, folder, forward_ref, join_mode)))

        await asyncio.gather(*worker_tasks)
    except asyncio.CancelledError:
        engine_exit_reason = "cancelled"
        raise
    except Exception as e:
        engine_exit_reason = "error"
        engine_error_text = str(e)[:700]
    finally:
        stop_event.set()
        monitor_state["active"] = False

        try:
            if producer_task:
                producer_task.cancel()
        except Exception:
            pass

        try:
            if monitor_task:
                monitor_task.cancel()
        except Exception:
            pass

        if engine_exit_reason == "precheck_failed":
            final_text = (
                "❌ **ПАРАЛЕЛЬНУ РОЗСИЛКУ НЕ ЗАПУЩЕНО**\n"
                "▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
                f"Причина: {engine_error_text or '-'}\n"
            )
            if engine_precheck_hint:
                final_text += f"{engine_precheck_hint}\n"
        else:
            final_text = (
                "🏁 **ПАРАЛЕЛЬНУ РОЗСИЛКУ ЗАВЕРШЕНО**\n"
                "▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
                f"✅ Успішно: {monitor_state['stats']['sent']}\n"
                f"❌ Помилок (Блоки/Мути): {monitor_state['stats']['errors']}\n"
            )
        try:
            if msg:
                await admin_app.edit_message_text(user_id, msg.id, final_text)
            else:
                await admin_app.send_message(user_id, final_text)
        except Exception:
            pass
        try:
            final_reason = engine_exit_reason
            try:
                st = db.get_engine_state(user_id, p_id, "group")
                desired_running = int(st[3]) if st else 1
                if desired_running == 0 and engine_exit_reason == "cancelled":
                    final_reason = "manual_stop"
            except Exception:
                final_reason = engine_exit_reason
            db.mark_engine_stopped(
                user_id,
                p_id,
                "group",
                run_token=run_token,
                reason=final_reason,
                error=engine_error_text,
            )
        except Exception:
            pass
        try:
            current_task = project_tasks.get(p_id)
            if current_task is asyncio.current_task():
                project_tasks.pop(p_id, None)
        except Exception:
            pass

async def execute_post(user_id, phone, c_id, link, title, text, photo, our_worker_ids, join_mode=True):
    row = db.execute_read_one("SELECT tg_id, chat_id, link, title FROM folder_chats WHERE id=?", (c_id,))
    if not row:
        return
    tg_id, chat_id, c_link, c_title = row

    forward_ref = None
    folder_id = None
    try:
        fwd_row = db.execute_read_one(
            "SELECT f.forward_ref, f.id FROM folders f JOIN folder_chats fc ON fc.folder_id = f.id WHERE fc.id = ?",
            (c_id,),
        )
        if fwd_row:
            forward_ref = fwd_row[0]
            folder_id = fwd_row[1]
    except Exception:
        pass

    target = None
    if tg_id:
        target = int(tg_id)
    elif chat_id:
        target = int(chat_id)
    else:
        target = c_link

    acc_stat = db.execute_read_one(
        "SELECT status, next_action_time FROM accounts WHERE phone=? AND user_id=?",
        (phone, user_id),
    )
    worker_username = ""
    try:
        u_row = db.execute_read_one(
            "SELECT username FROM accounts WHERE user_id=? AND phone=? LIMIT 1",
            (user_id, phone),
        )
        worker_username = ((u_row[0] if u_row else "") or "").strip()
        if worker_username and not worker_username.startswith("@"):
            worker_username = f"@{worker_username}"
    except Exception:
        worker_username = ""
    if acc_stat:
        status, next_act = acc_stat
        if status == "dead":
            return
        if status == "floodwait" and next_act and time.time() < next_act:
            return

    sess = f"session_{user_id}_{phone.replace('+', '')}"
    lock = get_session_lock(sess)

    async with lock:
        proxy_config = None
        try:
            raw_proxy = db.get_proxy(phone, user_id=user_id)
            proxy_config = format_pyrogram_proxy(raw_proxy)
        except Exception:
            pass

        dev_conf = get_device_config(phone)
        worker = Client(
            name=sess,
            workdir=get_user_sessions_dir(user_id),
            api_id=TDESKTOP_API_ID,
            api_hash=TDESKTOP_API_HASH,
            no_updates=True,
            proxy=proxy_config,
            device_model=dev_conf["model"],
            system_version=dev_conf["system"],
            app_version=dev_conf["app"],
        )

        try:
            set_worker_status(phone, f"🔍 Обробка: `{c_title}`")
            await worker.connect()

            if not isinstance(target, int):
                clean_username = (
                    (c_link or "")
                    .replace("https://t.me/", "")
                    .replace("@", "")
                    .lstrip("+")
                    .strip()
                    .split("/")[0]
                )

                found_in_dialogs = False
                if clean_username and "joinchat" not in clean_username:
                    async for dialog in worker.get_dialogs(limit=200):
                        if dialog.chat.username and dialog.chat.username.lower() == clean_username.lower():
                            target = dialog.chat.id
                            db.execute_write(
                                "UPDATE folder_chats SET tg_id=?, chat_id=? WHERE id=?",
                                (target, target, c_id),
                            )
                            found_in_dialogs = True
                            print(f"♻️ Знайшов {c_title} в діалогах (ID: {target})")
                            break

                if not found_in_dialogs:
                    if not join_mode:
                        db.execute_write(
                            "UPDATE folder_chats SET next_run_time=? WHERE id=?",
                            (int(time.time()) + 3600, c_id),
                        )
                        return

                    await asyncio.sleep(random.uniform(2, 5))
                    try:
                        chat_obj = await worker.join_chat(clean_username)
                        target = chat_obj.id
                        db.execute_write(
                            "UPDATE folder_chats SET tg_id=?, chat_id=? WHERE id=?",
                            (target, target, c_id),
                        )

                        set_worker_status(phone, "🧩 Вирішую капчу...")
                        await asyncio.sleep(random.uniform(3, 6))
                        welcome_result = await smart_captcha_solver(
                            worker,
                            target,
                            my_user,
                            clicked_cache=welcome_clicked_cache,
                        )
                        apply_welcome_stats(monitor_state["stats"], welcome_result)
                        await log_welcome_gate_result(user_id, phone, c_title, c_link, welcome_result)
                        if should_block_send_on_welcome(welcome_result):
                            backoff = compute_skip_backoff()
                            db.execute_write(
                                "UPDATE folder_chats SET next_run_time=? WHERE id=?",
                                (int(time.time()) + int(backoff), c_id),
                            )
                            set_worker_status(phone, f"🧩 Welcome lock {backoff}s")
                            return
                        await asyncio.sleep(random.uniform(20, 40))
                    except UserAlreadyParticipant:
                        chat_obj = await worker.get_chat(clean_username)
                        target = chat_obj.id
                        db.execute_write(
                            "UPDATE folder_chats SET tg_id=?, chat_id=? WHERE id=?",
                            (target, target, c_id),
                        )

            try:
                async for msg in worker.get_chat_history(target, limit=1):
                    sender_id = msg.from_user.id if msg.from_user else None
                    if sender_id and sender_id in our_worker_ids:
                        print(f"🪜 Anti-Ladder: Скіп {c_title} (останній пост наш)")
                        db.execute_write(
                            "UPDATE folder_chats SET next_run_time=? WHERE id=?",
                            (int(time.time()) + 600, c_id),
                        )
                        return
            except FloodWait:
                raise
            except Exception:
                pass

            set_worker_status(phone, "👀 Читаю чат...")
            try:
                await worker.read_chat_history(target)
            except Exception:
                pass

            await asyncio.sleep(random.uniform(15, 30))

            try:
                await worker.send_chat_action(target, enums.ChatAction.TYPING)
                typing_time = len(text) / 15 if text else 3
                await asyncio.sleep(min(max(2, typing_time), 8))
            except FloodWait:
                raise
            except Exception:
                await asyncio.sleep(2)

            set_worker_status(phone, "📤 Відправляю...")
            final_text = ""
            if text and not forward_ref:
                final_text = parse_spintax(text)
                final_text = mix_homoglyphs(final_text, probability=0.3) if "mix_homoglyphs" in globals() else final_text
                final_text = sanitize_outgoing_text(final_text)

            async def _do_send(send_target):
                if forward_ref:
                    from_chat, msg_id_s = forward_ref.split(":", 1)
                    source_peer = int(from_chat) if from_chat.lstrip("-").isdigit() else from_chat
                    try:
                        await worker.forward_messages(send_target, source_peer, int(msg_id_s))
                    except Exception as err:
                        if "PEER_ID_INVALID" in str(err).upper() or "CHANNEL_INVALID" in str(err).upper():
                            await worker.get_chat(source_peer)
                            await worker.forward_messages(send_target, source_peer, int(msg_id_s))
                        else:
                            raise err
                elif photo:
                    send_photo_obj = await prepare_unique_photo_payload(worker, photo)
                    if final_text:
                        await worker.send_photo(send_target, send_photo_obj, caption=final_text)
                    else:
                        await worker.send_photo(send_target, send_photo_obj)
                elif final_text:
                    await worker.send_message(send_target, final_text)
                return True

            sent_ok = False
            try:
                try:
                    sent_ok = await _do_send(target)
                except Exception as e:
                    if "PEER_ID_INVALID" in str(e).upper() or "CHANNEL_INVALID" in str(e).upper():
                        print(
                            f"🔄 Воркер {phone} не знає групи. "
                            f"peer={target} tg_id={tg_id} chat_id={chat_id} link={c_link}. "
                            f"Кешую через лінк..."
                        )

                        joined_via_join = False
                        if "joinchat" in (c_link or "") or "t.me/+" in (c_link or ""):
                            chat_obj = await worker.join_chat(c_link)
                            joined_via_join = True
                        else:
                            try:
                                chat_obj = await worker.get_chat(c_link)
                            except Exception:
                                clean_link = (
                                    (c_link or "")
                                    .replace("https://t.me/", "")
                                    .replace("@", "")
                                    .lstrip("+")
                                    .strip()
                                    .split("/")[0]
                                )
                                chat_obj = await worker.get_chat(clean_link)

                        actual_id = chat_obj.id
                        target = actual_id
                        if joined_via_join:
                            set_worker_status(phone, "🧩 Welcome verify...")
                            welcome_result = await smart_captcha_solver(
                                worker,
                                actual_id,
                                my_user,
                                clicked_cache=welcome_clicked_cache,
                            )
                            apply_welcome_stats(monitor_state["stats"], welcome_result)
                            await log_welcome_gate_result(user_id, phone, c_title, c_link, welcome_result)
                            if should_block_send_on_welcome(welcome_result):
                                backoff = compute_skip_backoff()
                                db.execute_write(
                                    "UPDATE folder_chats SET next_run_time=? WHERE id=?",
                                    (int(time.time()) + int(backoff), c_id),
                                )
                                set_worker_status(phone, f"🧩 Welcome lock {backoff}s")
                                return
                        try:
                            db.execute_write(
                                "UPDATE folder_chats SET tg_id=?, chat_id=? WHERE id=?",
                                (int(actual_id), int(actual_id), c_id),
                            )
                        except Exception:
                            pass

                        sent_ok = await _do_send(actual_id)
                        if sent_ok:
                            print(f"✅ Успішно відправлено після кешування в {actual_id}")
                    else:
                        raise

                if sent_ok:
                    print(f"📩 Успішно відправлено: {target}")
                    try:
                        db.mark_chat_global(c_id, 'active')
                    except Exception:
                        pass
                    await asyncio.sleep(random.randint(30, 60))

            except FloodWait:
                raise
            except Exception as e:
                err = str(e).upper()
                print(f"⏩ Скіп групи {target}: {err} (Миттєвий перехід)")

                if "BANNED_IN_CHAT" in err or "CHAT_WRITE_FORBIDDEN" in err or "USER_BANNED_IN_CHANNEL" in err:
                    try:
                        db.mark_worker_chat_status(phone, c_id, 'banned', user_id=user_id)
                    except Exception:
                        pass
                    return

                if "CHAT_RESTRICTED" in err:
                    try:
                        db.mark_worker_chat_status(phone, c_id, 'mute', int(time.time()) + 86400, user_id=user_id)
                    except Exception:
                        pass
                    return

                if "SLOWMODE_WAIT" in err:
                    wait = getattr(e, "value", 3600)
                    try:
                        db.mark_chat_global(c_id, 'slow_mode', int(time.time()) + int(wait))
                    except Exception:
                        pass
                    return

                if "PAYMENT_REQUIRED" in err or "PREMIUM_ACCOUNT_REQUIRED" in err:
                    try:
                        db.mark_chat_global(c_id, 'premium_only')
                    except Exception:
                        pass
                    return

                if "PEER_ID_INVALID" in err or "CHAT_ADMIN_REQUIRED" in err or "USERNAME NOT FOUND" in err:
                    try:
                        db.mark_chat_global(c_id, 'dead_link')
                    except Exception:
                        pass
                    return

                if "FLOOD_WAIT" in err:
                    wait = getattr(e, "value", 300)
                    try:
                        db.execute_write(
                            "UPDATE accounts SET next_action_time=? WHERE phone=? AND user_id=?",
                            (int(time.time()) + int(wait), phone, user_id),
                        )
                    except Exception:
                        pass
                    raise

                monitor_state["stats"]["errors"] += 1
                return

            if sent_ok:
                monitor_state["stats"]["sent"] += 1
                set_worker_status(phone, f"✅ Done: `{c_title}`")

                now_i = int(time.time())
                today = time.localtime().tm_yday
                db.execute_write(
                    "UPDATE accounts SET last_action_time=?, daily_sent_count=daily_sent_count+1, last_reset_day=? WHERE phone=? AND user_id=?",
                    (now_i, today, phone, user_id),
                )

                try:
                    log_target = get_log_target()
                    if log_target:
                        dev_conf = get_device_config(phone)
                        log_text = (
                            f"✅ **Успішна відправка!**\n"
                            f"👤 Воркер: `{phone}` | Username: `{worker_username or '-'}`\n"
                            f"📂 Група: `{c_title}`\n"
                            f"🔗 Лінк: {c_link}\n"
                            f"🤖 Пристрій: `{dev_conf['model']}`"
                        )
                        await admin_app.send_message(log_target, log_text, disable_web_page_preview=True)
                except Exception as e:
                    print(f"⚠️ Не вдалося надіслати лог: {e}")

        except FloodWait as e:
            wait_sec = e.value
            lift_time = int(time.time() + wait_sec + 10)
            print(f"🟡 {phone} FloodWait: {wait_sec}s. Шукаю заміну!")

            db.execute_write(
                "UPDATE accounts SET status='floodwait', status_reason=?, next_action_time=?, role='reserve' WHERE phone=? AND user_id=?",
                (f"Send FW {wait_sec}s", lift_time, phone, user_id),
            )

            if folder_id:
                db.unbind_account_from_folder(folder_id, phone, user_id=user_id)

            reserve_row = db.execute_read_one(
                """
                SELECT phone FROM accounts
                WHERE user_id=? AND role='reserve' AND status!='dead' AND (status!='floodwait' OR next_action_time < ?)
                LIMIT 1
                """,
                (user_id, int(time.time())),
            )

            if reserve_row and folder_id:
                new_phone = reserve_row[0]
                db.execute_write(
                    "UPDATE accounts SET role='core' WHERE phone=? AND user_id=?",
                    (new_phone, user_id),
                    commit=False,
                )
                db.bind_account_to_folder(folder_id, new_phone, user_id=user_id)
                db.commit_safe()
                try:
                    await admin_app.send_message(
                        user_id,
                        f"🔄 **АВТО-ЗАМІНА!**\nВоркер `{phone}` зловив FloodWait на {wait_sec}с.\nНа поле вийшов резерв: `{new_phone}` 🟢",
                    )
                except Exception:
                    pass
            else:
                db.commit_safe()
                try:
                    await admin_app.send_message(
                        user_id,
                        f"⚠️ **УВАГА!**\nВоркер `{phone}` зловив FloodWait на {wait_sec}с.\nВільних резервних акаунтів немає! Навантаження перерозподілено між живими.",
                    )
                except Exception:
                    pass

            db.execute_write(
                "UPDATE folder_chats SET next_run_time=? WHERE id=?",
                (int(time.time()) + 180, c_id),
            )

        except (UserBannedInChannel, ChatWriteForbidden, ChatAdminRequired, ChatRestricted) as e:
            print(f"⛔️ Бан або мут при відправці: {c_title}. ВИДАЛЯЮ.")

            try:
                print(f"🛑 Воркер {phone} отримав обмеження! Виводжу з експлуатації...")
                db.execute_write(
                    "UPDATE accounts SET role='reserve', status='restricted', status_reason='Spam Restricted' WHERE phone=? AND user_id=?",
                    (phone, user_id),
                )
                if folder_id:
                    db.unbind_account_from_folder(folder_id, phone, user_id=user_id)
                reserve_row = None
                try:
                    reserve_row = db.execute_read_one(
                        """
                        SELECT phone FROM accounts
                        WHERE user_id=? AND role='reserve'
                          AND phone != ?
                          AND status!='dead'
                          AND (status!='floodwait' OR next_action_time < ?)
                        LIMIT 1
                        """,
                        (user_id, phone, int(time.time())),
                    )
                except Exception:
                    reserve_row = None

                if reserve_row and folder_id:
                    new_phone = reserve_row[0]
                    db.execute_write(
                        "UPDATE accounts SET role='core' WHERE phone=? AND user_id=?",
                        (new_phone, user_id),
                        commit=False,
                    )
                    db.bind_account_to_folder(folder_id, new_phone, user_id=user_id)
                    db.commit_safe()
                    try:
                        await admin_app.send_message(
                            user_id,
                            f"🔄 **АВТО-ЗАМІНА!**\nВоркер `{phone}` отримав обмеження від Telegram.\nНа поле вийшов резерв: `{new_phone}` 🟢",
                        )
                    except Exception:
                        pass
                else:
                    db.commit_safe()
                    try:
                        await admin_app.send_message(
                            user_id,
                            f"🚨 **Воркер забанений!**\nАкаунт `{phone}` отримав обмеження від Telegram і переведений у Резерв 🟠.\nВільних резервних акаунтів немає — перерозподіли групи вручну.",
                        )
                    except Exception:
                        pass
            except Exception:
                pass

            try:
                db.execute_write("UPDATE folder_chats SET status='forbidden' WHERE id=?", (c_id,))
            except Exception:
                pass
            try:
                await worker.leave_chat(target)
            except Exception:
                pass

        except Exception as e:
            if isinstance(e, RPCError):
                err_msg = str(e)

                if "SLOWMODE_WAIT" in err_msg:
                    wait_sec = getattr(e, "value", None)
                    try:
                        wait_sec = int(wait_sec) if wait_sec is not None else 600
                    except Exception:
                        wait_sec = 600
                    try:
                        db.execute_write(
                            "UPDATE folder_chats SET next_run_time=? WHERE id=?",
                            (int(time.time()) + int(wait_sec) + 10, c_id),
                        )
                    except Exception:
                        pass
                    print(f"⏳ У чаті {c_id} включено Slowmode. Пропускаємо...")
                    return

                if "CHAT_WRITE_FORBIDDEN" in err_msg or "USER_BANNED_IN_CHANNEL" in err_msg:
                    print(f"🚫 Чат {c_id} недоступний для запису. Позначаю як forbidden...")
                    try:
                        db.execute_write("UPDATE folder_chats SET status='forbidden' WHERE id=?", (c_id,))
                    except Exception:
                        pass
                    return

                if "PEER_ID_INVALID" in err_msg or "Peer id invalid" in err_msg:
                    print(f"❓ Чат {c_id} не знайдено. Позначаю як invalid...")
                    try:
                        db.execute_write("UPDATE folder_chats SET status='invalid' WHERE id=?", (c_id,))
                    except Exception:
                        pass
                    return

            if isinstance(e, RPCError) and (
                "USER_BANNED_IN_CHANNEL" in str(e) or "CHAT_WRITE_FORBIDDEN" in str(e)
            ):
                print(f"🛑 Воркер {phone} отримав обмеження! Виводжу з експлуатації...")
                try:
                    db.execute_write(
                        "UPDATE accounts SET role='reserve', status='restricted', status_reason='Spam Restricted' WHERE phone=? AND user_id=?",
                        (phone, user_id),
                    )
                    if folder_id:
                        db.unbind_account_from_folder(folder_id, phone, user_id=user_id)
                    reserve_row = None
                    try:
                        reserve_row = db.execute_read_one(
                            """
                            SELECT phone FROM accounts
                            WHERE user_id=? AND role='reserve'
                              AND phone != ?
                              AND status!='dead'
                              AND (status!='floodwait' OR next_action_time < ?)
                            LIMIT 1
                            """,
                            (user_id, phone, int(time.time())),
                        )
                    except Exception:
                        reserve_row = None

                    if reserve_row and folder_id:
                        new_phone = reserve_row[0]
                        db.execute_write(
                            "UPDATE accounts SET role='core' WHERE phone=? AND user_id=?",
                            (new_phone, user_id),
                            commit=False,
                        )
                        db.bind_account_to_folder(folder_id, new_phone, user_id=user_id)

                    db.commit_safe()
                except Exception:
                    pass

                if folder_id:
                    try:
                        reserve_row = db.execute_read_one(
                            "SELECT phone FROM accounts WHERE user_id=? AND role='core' AND status!='dead' ORDER BY last_action_time ASC LIMIT 1",
                            (user_id,),
                        )
                    except Exception:
                        reserve_row = None

                try:
                    if folder_id and reserve_row:
                        await admin_app.send_message(
                            user_id,
                            f"🔄 **АВТО-ЗАМІНА!**\nВоркер `{phone}` отримав обмеження від Telegram.\nРезерв/заміна підв'язана до проєкту 🟢",
                        )
                    else:
                        await admin_app.send_message(
                            user_id,
                            f"🚨 **Воркер забанений!**\nАкаунт `{phone}` отримав обмеження від Telegram і переведений у Резерв 🟠.\nВільних резервних акаунтів немає — перерозподіли групи вручну.",
                        )
                except Exception:
                    pass
            else:
                print(f"❌ Generic Send Error: {e}")
                monitor_state["stats"]["errors"] += 1

        finally:
            try:
                if worker.is_connected:
                    await worker.disconnect()
            except Exception:
                pass
            
            

async def check_and_forward_messages(user_id, phone):
    session_file = f"session_{user_id}_{phone.replace('+', '')}"
    lock = get_session_lock(session_file)
    lock_info = try_acquire_worker_lock(user_id, phone)
    if lock_info is False:
        return

    sess_path = os.path.join(get_user_sessions_dir(user_id), f"{session_file}.session")
    if not os.path.exists(sess_path):
        release_worker_lock(user_id, lock_info)
        return

    inflight_key = (user_id, phone)
    if inflight_key in leads_monitor_inflight:
        release_worker_lock(user_id, lock_info)
        return

    # Якщо акаунт зараз зайнятий розсилкою/вступом - пропускаємо
    if lock.locked():
        release_worker_lock(user_id, lock_info)
        return

    leads_monitor_inflight.add(inflight_key)

    async with lock:
        proxy_config = None
        try:
            raw_proxy = db.get_proxy(phone, user_id=user_id)
            proxy_config = format_pyrogram_proxy(raw_proxy)
        except Exception:
            proxy_config = None

        dev_conf = get_device_config(phone)

        worker = Client(
            name=session_file,
            workdir=get_user_sessions_dir(user_id),
            api_id=TDESKTOP_API_ID,
            api_hash=TDESKTOP_API_HASH,
            no_updates=True,
            sleep_threshold=30,
            proxy=proxy_config,
            device_model=dev_conf["model"],
            system_version=dev_conf["system"],
            app_version=dev_conf["app"],
        )
        try:
            await asyncio.wait_for(worker.connect(), timeout=20)

            # Handshake only when relay path is DM to owner.
            hs_key = (int(user_id), str(phone))
            relay_target_probe, _relay_fallback_probe = await resolve_pm_relay_target(user_id)
            if relay_target_probe == int(user_id) and hs_key not in leads_monitor_handshake_done:
                try:
                    await worker.send_message(user_id, f"🔔 PM relay active for `{phone}`")
                    leads_monitor_handshake_done.add(hs_key)
                    await asyncio.sleep(random.uniform(0.8, 1.5))
                except Exception:
                    pass

            started_at = time.time()
            time_budget_s = 12
            scanned = 0

            async for dialog in worker.get_dialogs():
                scanned += 1
                if scanned >= 1000:
                    break
                if (time.time() - started_at) > time_budget_s:
                    break
                try:
                    if dialog.chat.type != enums.ChatType.PRIVATE:
                        continue
                    if not dialog.unread_messages_count or dialog.unread_messages_count <= 0:
                        continue

                    if dialog.chat.id in [777000, 42777]:
                        try:
                            await worker.read_chat_history(dialog.chat.id)
                        except Exception:
                            pass
                        continue

                    async for msg in worker.get_chat_history(dialog.chat.id, limit=dialog.unread_messages_count):
                        try:
                            sender = getattr(msg, "from_user", None)
                            sender_id = getattr(sender, "id", None) if sender else None
                            sender_username = getattr(sender, "username", None) if sender else None
                            sender_name = ""
                            try:
                                if sender:
                                    sender_name = " ".join([x for x in [getattr(sender, "first_name", ""), getattr(sender, "last_name", "")] if x]).strip()
                            except Exception:
                                sender_name = ""

                            relay_target, relay_fallback_dm = await resolve_pm_relay_target(user_id)
                            if relay_target is None:
                                pm_relay_stats["drop_no_target"] += 1
                                continue

                            ts_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                            header = (
                                "📩 **PM Relay**\n"
                                f"👑 owner: `{user_id}`\n"
                                f"🤖 worker: `{phone}`\n"
                                f"🕒 `{ts_str}`"
                            )
                            if sender_id:
                                header += f"\n🆔 sender: `{sender_id}`"
                            if sender_username:
                                header += f"\n@{sender_username}"
                            if sender_name:
                                header += f"\n📝 {sender_name}"

                            delivered = False
                            try:
                                await admin_app.send_message(relay_target, header, disable_web_page_preview=True)
                            except Exception:
                                pass

                            try:
                                await msg.forward(relay_target)
                                delivered = True
                            except Exception:
                                fallback_text = (getattr(msg, "text", None) or getattr(msg, "caption", None) or "").strip()
                                if fallback_text:
                                    fallback_payload = f"📝 **Fallback message body**\n{fallback_text}"
                                else:
                                    media_kind = str(getattr(msg, "media", None) or "unknown")
                                    fallback_payload = f"🧩 **Fallback**: media message (`{media_kind}`), forward failed."
                                try:
                                    await admin_app.send_message(relay_target, fallback_payload, disable_web_page_preview=True)
                                    delivered = True
                                except Exception:
                                    delivered = False

                            if delivered:
                                if relay_fallback_dm:
                                    pm_relay_stats["fallback_dm"] += 1
                                else:
                                    pm_relay_stats["ok"] += 1
                                db.increment_leads(user_id)
                        except Exception as e:
                            print(f"Forward error {phone}: {e}")

                    try:
                        await worker.read_chat_history(dialog.chat.id)
                    except Exception:
                        pass
                except Exception:
                    continue
        except Exception:
            pass
        finally:
            try:
                if worker.is_connected:
                    await asyncio.wait_for(worker.disconnect(), timeout=10)
            except Exception:
                pass
            try:
                leads_monitor_inflight.discard(inflight_key)
            except Exception:
                pass
            release_worker_lock(user_id, lock_info)

async def apply_stealth_mode(client, message, user_id, phone):
    msg = await admin_app.send_message(user_id, "🥷 Вмикаю Stealth...")
    sess = f"session_{user_id}_{phone.replace('+', '')}"

    lock = get_session_lock(sess)
    if lock.locked():
        await msg.edit_text("⚠️ Акаунт зараз зайнятий розсилкою або вступом. Спробуй пізніше.")
        return

    async with lock:
        proxy_config = None
        try:
            raw_proxy = db.get_proxy(phone, user_id=user_id)
            proxy_config = format_pyrogram_proxy(raw_proxy)
        except Exception:
            proxy_config = None
        dev_conf = get_device_config(phone)
        worker = Client(
            name=sess,
            workdir=get_user_sessions_dir(user_id),
            api_id=TDESKTOP_API_ID,
            api_hash=TDESKTOP_API_HASH,
            no_updates=True,
            sleep_threshold=60,
            proxy=proxy_config,
            device_model=dev_conf["model"],
            system_version=dev_conf["system"],
            app_version=dev_conf["app"],
        )
        try:
            await worker.connect()
            await worker.invoke(SetPrivacy(key=InputPrivacyKeyStatusTimestamp(), rules=[InputPrivacyValueDisallowAll()]))
            await worker.invoke(SetPrivacy(key=InputPrivacyKeyPhoneNumber(), rules=[InputPrivacyValueDisallowAll()]))
            await worker.disconnect()
            await msg.edit_text(f"🥷 Stealth увімкнено для {phone}!")
        except Exception as e:
            await msg.edit_text(f"Err: {e}")

async def check_spamblock(client, message, user_id, phone):
    msg = await admin_app.send_message(user_id, "🏥 Перевірка...")
    session_file = f"session_{user_id}_{phone.replace('+', '')}"

    lock = get_session_lock(session_file)
    if lock.locked():
        await msg.edit_text("⚠️ Акаунт зараз зайнятий розсилкою або вступом. Спробуй пізніше.")
        return

    async with lock:
        proxy_config = None
        try:
            raw_proxy = db.get_proxy(phone, user_id=user_id)
            proxy_config = format_pyrogram_proxy(raw_proxy)
        except Exception:
            proxy_config = None
        dev_conf = get_device_config(phone)
        worker = Client(
            name=session_file,
            workdir=get_user_sessions_dir(user_id),
            api_id=TDESKTOP_API_ID,
            api_hash=TDESKTOP_API_HASH,
            no_updates=True,
            sleep_threshold=60,
            proxy=proxy_config,
            device_model=dev_conf["model"],
            system_version=dev_conf["system"],
            app_version=dev_conf["app"],
        )
        try:
            await worker.connect()
            await worker.send_message("SpamBot", "/start")
            await asyncio.sleep(1)
            async for m in worker.get_chat_history("SpamBot", limit=1):
                await msg.edit_text(f"🏥 **Статус {phone}:**\n\n{m.text}")
                break
            await worker.disconnect()
        except Exception as e:
            await msg.edit_text(f"❌ Помилка: {e}")

async def run_auto_joiner(user_id, p_id):
    """
    Фоновий вступ (Background Mode).
    Не блокує інтерфейс бота.
    """
    chats = db.cursor.execute("SELECT title, link FROM folder_chats WHERE folder_id = ?", (p_id,)).fetchall()
    workers = [w[0] for w in db.get_folder_accounts(p_id)]
    
    if not chats:
        await admin_app.send_message(user_id, f"🤷‍♂️ **Вступ P{p_id}:** Немає груп.")
        return
    if not workers:
        await admin_app.send_message(user_id, f"❌ **Вступ P{p_id}:** Немає активних воркерів!")
        return

    await admin_app.send_message(
        user_id,
        f"🚀 **Авто-вступ P{p_id} почався у фоні!**\nГруп: {len(chats)}\nТи можеш користуватися ботом далі.",
    )

    async def background_task():
        tasks = []
        for i, phone in enumerate(workers):
            my_chunk = chats[i::len(workers)]
            if my_chunk:
                tasks.append(worker_safe_join_task(user_id, phone, my_chunk))

        if tasks:
            await asyncio.gather(*tasks)

        await admin_app.send_message(
            user_id,
            f"✅ **Авто-вступ P{p_id} завершено!**\nВсі воркери відпрацювали.",
        )

    asyncio.create_task(background_task())

async def worker_safe_join_task(user_id, phone, chats):
    """
    Безпечний вступ одного воркера в список груп.
    """
    sess = f"session_{user_id}_{phone.replace('+', '')}"
    proxy_config = None
    try:
        raw_proxy = db.get_proxy(phone, user_id=user_id)
        proxy_config = format_pyrogram_proxy(raw_proxy)
    except Exception:
        proxy_config = None
    dev_conf = get_device_config(phone)
    client = Client(
        name=sess,
        workdir=get_user_sessions_dir(user_id),
        api_id=TDESKTOP_API_ID,
        api_hash=TDESKTOP_API_HASH,
        no_updates=True,
        sleep_threshold=60,
        proxy=proxy_config,
        device_model=dev_conf["model"],
        system_version=dev_conf["system"],
        app_version=dev_conf["app"],
    )

    try:
        await client.connect()
        me = await client.get_me()
        welcome_clicked_cache = set()

        for chat in chats:
            title = chat[0] if len(chat) > 0 else ""
            link = chat[1] if len(chat) > 1 else ""

            try:
                if "joinchat" in link:
                    target = link
                else:
                    target = link.replace("https://t.me/", "").replace("@", "").lstrip("+").strip()

                joined_chat = await client.join_chat(target)
                welcome_target = getattr(joined_chat, "id", None) or target
                welcome_result = await smart_captcha_solver(
                    client,
                    welcome_target,
                    me,
                    clicked_cache=welcome_clicked_cache,
                )
                await log_welcome_gate_result(user_id, phone, title, link, welcome_result)
                await asyncio.sleep(random.randint(30, 60))

            except UserAlreadyParticipant:
                pass

            except FloodWait as e:
                print(f"🟡 {phone} FloodWait на вступі: {e.value}s")
                await asyncio.sleep(e.value + 5)

            except Exception as e:
                print(f"Join Error {phone} -> {link}: {e}")
                await asyncio.sleep(5)

    except Exception as e:
        print(f"Worker {phone} died during join: {e}")
    finally:
        try:
            await client.disconnect()
        except Exception:
            pass 


async def get_already_joined_ids(worker):
    joined_ids = set()
    try:
        async for dialog in worker.get_dialogs():
            try:
                joined_ids.add(dialog.chat.id)
            except Exception:
                pass
    except Exception as e:
        print(f"⚠️ Помилка отримання діалогів: {e}")
    return joined_ids


async def worker_join_routine(user_id, phone, queue, progress_callback):
    """
    Індивідуальна перевірка та розумний вступ.
    """
    sess = f"session_{user_id}_{phone.replace('+', '')}"
    lock = get_session_lock(sess)
    lock_info = try_acquire_worker_lock(user_id, phone)
    if lock_info is False:
        await progress_callback(phone, "⛔️ Воркер зайнятий")
        return

    proxy_config = None
    try:
        raw_proxy = db.get_proxy(phone, user_id=user_id)
        proxy_config = format_pyrogram_proxy(raw_proxy)
    except Exception:
        proxy_config = None

    dev_conf = get_device_config(phone) if "get_device_config" in globals() else None

    try:
        async with lock:
            client_args = {
                "name": sess,
                "workdir": get_user_sessions_dir(user_id),
                "api_id": TDESKTOP_API_ID,
                "api_hash": TDESKTOP_API_HASH,
                "no_updates": True,
                "proxy": proxy_config,
            }
            if dev_conf:
                client_args.update(
                    {
                        "device_model": dev_conf["model"],
                        "system_version": dev_conf["system"],
                        "app_version": dev_conf["app"],
                    }
                )

            worker = Client(**client_args)

            try:
                await worker.connect()
                me = await worker.get_me()
                welcome_clicked_cache = set()

                await progress_callback(phone, "🔍 Аналізую чати...")
                my_joined_ids = await get_already_joined_ids(worker)
    
                needed_to_join = []
                for item in (queue or []):
                    c_id, title, link, known_tg_id = item
                    try:
                        if known_tg_id and int(known_tg_id) in my_joined_ids:
                            continue
                    except Exception:
                        pass
                    needed_to_join.append(item)
    
                total_new = len(needed_to_join)
                if total_new == 0:
                    await progress_callback(phone, "✅ Вже у всіх групах.")
                    return
    
                await progress_callback(phone, f"📥 Треба вступити: {total_new}")
                await asyncio.sleep(2)
    
                for i, item in enumerate(needed_to_join):
                    if not active_join_processes.get(user_id, True):
                        await progress_callback(phone, "🛑 Зупинено.")
                        break
    
                    c_id, title, link, known_tg_id = item
                    target_link = link
                    if "t.me/+" not in link and "joinchat" not in link:
                        target_link = link.replace("https://t.me/", "").replace("@", "").lstrip("+").strip()
    
                    try:
                        await progress_callback(phone, f"🔄 [{i+1}/{total_new}] Вступ: {title[:15]}")
    
                        joined_chat = await worker.join_chat(target_link)
                        new_id = getattr(joined_chat, "id", None)
                        if new_id:
                            db.execute_write(
                                """
                                UPDATE folder_chats
                                SET tg_id=?
                                WHERE id=? AND folder_id IN (
                                    SELECT id FROM folders WHERE user_id=?
                                )
                                """,
                                (int(new_id), c_id, user_id),
                            )
    
                        await asyncio.sleep(random.randint(3, 5))
                        welcome_result = await smart_captcha_solver(
                            worker,
                            new_id or target_link,
                            me,
                            clicked_cache=welcome_clicked_cache,
                        )
                        await log_welcome_gate_result(user_id, phone, title, link, welcome_result)
                        await asyncio.sleep(random.randint(40, 70))
    
                    except FloodWait as e:
                        await progress_callback(phone, f"⏳ Flood: {e.value}s")
                        await asyncio.sleep(e.value + 5)
                    except Exception as e:
                        await progress_callback(phone, f"❌ Помилка: {str(e)[:15]}")

            finally:
                try:
                    if worker.is_connected:
                        await worker.disconnect()
                except Exception:
                    pass
                await progress_callback(phone, "🏁 Готово.")
    finally:
        release_worker_lock(user_id, lock_info)


async def get_best_worker(folder_id, banned_phones, user_id):
    """Шукає найменш навантаженого вільного воркера."""
    folder_workers = [w[0] for w in db.get_folder_accounts_filtered(folder_id, only_core=True)]
    candidates = [p for p in folder_workers if p not in banned_phones]
    if not candidates:
        return None

    placeholders = ",".join(["?"] * len(candidates))
    now = int(time.time())

    query = f"""
        SELECT phone 
        FROM accounts
        WHERE phone IN ({placeholders})
          AND user_id = ?
          AND status != 'dead'
          AND COALESCE(next_action_time, 0) <= ?
        ORDER BY last_action_time ASC
    """
    rows = db.cursor.execute(query, list(candidates) + [user_id, now]).fetchall()

    for row in rows:
        phone = row[0]
        sess = f"session_{user_id}_{phone.replace('+', '')}"
        lock = get_session_lock(sess)
        if not lock.locked():
            return phone

    return None


async def scrape_chat_folder(user_id, link):
    try:
        if "addlist/" in link:
            slug = link.split("addlist/")[1].split("?")[0].strip()
        else:
            return []
    except Exception:
        return []

    accounts = db.get_active_accounts(user_id)
    if not accounts:
        return []

    phone = accounts[0][0]
    sess = f"session_{user_id}_{phone.replace('+', '')}"
    proxy_config = None
    try:
        raw_proxy = db.get_proxy(phone, user_id=user_id)
        proxy_config = format_pyrogram_proxy(raw_proxy)
    except Exception:
        proxy_config = None

    worker = Client(
        name=sess,
        workdir=get_user_sessions_dir(user_id),
        api_id=TDESKTOP_API_ID,
        api_hash=TDESKTOP_API_HASH,
        no_updates=True,
        sleep_threshold=60,
        proxy=proxy_config,
    )

    found_chats = []
    try:
        await worker.connect()
        invite = await worker.invoke(CheckChatlistInvite(slug=slug))

        if isinstance(invite, ChatlistInvite):
            for peer in invite.chats:
                if getattr(peer, "username", None):
                    peer_link = f"https://t.me/{peer.username}"
                    title = getattr(peer, "title", peer_link)
                    found_chats.append((title, peer_link))

    except Exception as e:
        print(f"Folder Scrape Error: {e}")
    finally:
        try:
            await worker.disconnect()
        except Exception:
            pass

    return found_chats

async def auto_join_task(user_id, p_id, link, title):
    """
    Фоновий процес: Всі прикріплені воркери вступають в одну групу по черзі.
    """
    workers = [w[0] for w in db.get_folder_accounts(p_id)]
    if not workers:
        return

    try:
        await admin_app.send_message(
            user_id,
            f"🏃 **Авто-вступ:** {len(workers)} воркерів почали заходити в `{title}`\nІнтервал: 10 сек.",
        )
    except Exception:
        pass

    for phone in workers:
        sess = f"session_{user_id}_{phone.replace('+', '')}"
        if not os.path.exists(os.path.join(get_user_sessions_dir(user_id), f"{sess}.session")):
            continue

        lock = get_session_lock(sess)

        async with lock:
            proxy_config = None
            try:
                raw_proxy = db.get_proxy(phone, user_id=user_id)
                proxy_config = format_pyrogram_proxy(raw_proxy)
            except Exception:
                proxy_config = None

            dev_conf = get_device_config(phone)

            client = Client(
                name=sess,
                workdir=get_user_sessions_dir(user_id),
                api_id=TDESKTOP_API_ID,
                api_hash=TDESKTOP_API_HASH,
                no_updates=True,
                sleep_threshold=60,
                proxy=proxy_config,
                device_model=dev_conf["model"],
                system_version=dev_conf["system"],
                app_version=dev_conf["app"],
            )

            joined = False
            welcome_clicked_cache = set()
            me = None
            while not joined:
                try:
                    await client.connect()
                    if me is None:
                        me = await client.get_me()

                    target = link
                    if "t.me/+" not in link and "joinchat" not in link:
                        target = link.replace("https://t.me/", "").replace("@", "").lstrip("+").strip()

                    # If already in dialogs, avoid join_chat (prevents ResolveUsername flood)
                    existing_chat_id = None
                    try:
                        if isinstance(target, str) and target and not target.lstrip("-").isdigit():
                            async for dialog in client.get_dialogs(limit=200):
                                if getattr(dialog.chat, "username", None) == target:
                                    existing_chat_id = dialog.chat.id
                                    break
                    except Exception:
                        existing_chat_id = None

                    if existing_chat_id is not None:
                        joined_this_group = True
                        worker_statuses[phone] = "ℹ️ Вже тут"
                        stats["exists"] += 1
                        try:
                            db.cursor.execute(
                                "UPDATE folder_chats SET chat_id = COALESCE(chat_id, ?), tg_id = COALESCE(tg_id, ?) WHERE folder_id = ? AND link = ?",
                                (int(existing_chat_id), int(existing_chat_id), p_id, link),
                            )
                            db.commit_safe()
                        except Exception:
                            pass
                        await update_display(i, link)
                        continue

                    joined_chat = await client.join_chat(target)
                    welcome_target = getattr(joined_chat, "id", None) or target
                    welcome_result = await smart_captcha_solver(
                        client,
                        welcome_target,
                        me,
                        clicked_cache=welcome_clicked_cache,
                    )
                    await log_welcome_gate_result(user_id, phone, title, link, welcome_result)
                    joined = True

                except UserAlreadyParticipant:
                    joined = True

                except FloodWait as e:
                    print(f"🟡 {phone} FloodWait {e.value}s. Waiting...")
                    try:
                        await client.disconnect()
                    except Exception:
                        pass
                    await asyncio.sleep(e.value + 2)
                    continue

                except Exception as e:
                    print(f"❌ {phone} Join Error: {e}")
                    joined = True

                finally:
                    try:
                        await client.disconnect()
                    except Exception:
                        pass

        await asyncio.sleep(10)

    try:
        await admin_app.send_message(user_id, f"✅ **Авто-вступ завершено:** `{title}`")
    except Exception:
        pass


async def run_mass_joiner(user_id, p_id, queue_data, status_msg, base_text):
    """
    Запускає вступ паралельно для всіх воркерів.
    queue_data = список (title, link)
    """
    active_join_processes[user_id] = True

    all_chats = db.cursor.execute(
        "SELECT id, title, link, tg_id FROM folder_chats WHERE folder_id = ?",
        (p_id,),
    ).fetchall()

    workers = [w[0] for w in db.get_folder_accounts(p_id)]

    if not workers or not all_chats:
        try:
            await status_msg.edit("❌ Немає воркерів або груп.")
        except Exception:
            pass
        return

    worker_status = {phone: "🚀 Старт" for phone in workers}

    last_update = 0

    async def update_status(phone, text):
        nonlocal last_update
        worker_status[phone] = text

        now = time.time()
        if now - last_update > 3:
            report = f"{base_text}\n▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
            for w, s in worker_status.items():
                report += f"👤 `{w}`: {s}\n"
            stop_kb = InlineKeyboardMarkup(
                [[InlineKeyboardButton("🛑 ЗУПИНИТИ ВСТУП", callback_data=f"stop_join:{p_id}")]]
            )
            try:
                await status_msg.edit(report, reply_markup=stop_kb)
                last_update = now
            except Exception:
                pass

    tasks = []
    for phone in workers:
        my_queue = list(all_chats)
        random.shuffle(my_queue)
        tasks.append(asyncio.create_task(worker_join_routine(user_id, phone, my_queue, update_status)))

    await asyncio.gather(*tasks)

    active_join_processes.pop(user_id, None)

    try:
        await status_msg.edit(
            f"🏁 **Масовий вступ завершено або зупинено.**",
            reply_markup=None,
        )
    except Exception:
        pass

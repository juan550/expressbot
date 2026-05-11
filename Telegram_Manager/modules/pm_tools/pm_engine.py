import asyncio
import random
import re
import time

from pyrogram import Client, enums
from pyrogram.errors import FloodWait


async def run_pm_engine(
    *,
    admin_app,
    db,
    user_id,
    p_id,
    get_best_worker,
    get_device_config,
    get_session_lock,
    mix_homoglyphs,
    parse_spintax=None,
    prepare_unique_photo_payload=None,
    SESSIONS_DIR,
    TDESKTOP_API_ID,
    TDESKTOP_API_HASH,
    try_acquire_worker_lock=None,
    release_worker_lock=None,
):
    folder = None
    base_text = None
    photo = None
    parse_model = None
    parse_bg = None
    parse_pattern = None

    if p_id is not None:
        folder = db.get_folder_by_id(p_id)
        if not folder:
            try:
                await admin_app.send_message(user_id, "❌ Проєкт не знайдено.")
            except Exception:
                pass
            return

        base_text = folder[3]
        photo = folder[4]
        try:
            parse_model = folder[13]
            parse_bg = folder[14]
            parse_pattern = folder[15]
        except Exception:
            pass

    try:
        row = db.cursor.execute(
            "SELECT content_text, content_photo, parse_model, parse_bg, parse_pattern FROM global_pm_settings WHERE user_id=?",
            (user_id,),
        ).fetchone()
        if row:
            if row[0] or row[1]:
                base_text = row[0]
                photo = row[1]
            if row[2]:
                parse_model = row[2]
            if row[3]:
                parse_bg = row[3]
            if row[4]:
                parse_pattern = row[4]
    except Exception:
        pass

    if not base_text and not photo:
        try:
            await admin_app.send_message(user_id, "❌ Немає тексту або фото для розсилки. Налаштуй повідомлення!")
        except Exception:
            pass
        return

    if not parse_model:
        try:
            await admin_app.send_message(user_id, "❌ Не налаштовано «Модель» для пошуку в @PriceNFTbot!")
        except Exception:
            pass
        return

    msg_status = None
    try:
        msg_status = await admin_app.send_message(
            user_id,
            "🚀 **Запуск розумної розсилки On-the-fly!**\nІніціалізація...",
        )
    except Exception:
        msg_status = None

    banned_phones = []

    async def _get_best_worker_global(banned):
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
        for r in rows:
            if not r or not r[0]:
                continue
            phone = r[0]
            if phone in banned:
                continue
            sess_name = f"session_{user_id}_{phone.replace('+', '')}"
            lock = get_session_lock(sess_name)
            if not lock.locked():
                return phone
        return None

    async def _update_status(text: str):
        if not msg_status:
            return
        try:
            await msg_status.edit(text)
        except Exception:
            pass

    target_bot = "PriceNFTbot"

    async def click_inline_btn(worker: Client, msg_obj, target_text: str) -> bool:
        rm = getattr(msg_obj, "reply_markup", None)
        if not rm or not hasattr(rm, "inline_keyboard"):
            return False
        for r in rm.inline_keyboard:
            for btn in r:
                if target_text.lower() in (getattr(btn, "text", "") or "").lower():
                    try:
                        await worker.request_callback_answer(msg_obj.chat.id, msg_obj.id, btn.callback_data)
                        return True
                    except Exception:
                        return False
        return False

    while True:
        if p_id is None:
            worker_phone = await _get_best_worker_global(banned_phones)
        else:
            worker_phone = await get_best_worker(p_id, banned_phones, user_id)
        if not worker_phone:
            await _update_status("🛑 **Стоп:** Усі воркери недоступні (бан / floodwait / restricted).")
            break

        sess = f"session_{user_id}_{worker_phone.replace('+', '')}"
        lock = get_session_lock(sess)
        lock_info = None
        if callable(try_acquire_worker_lock):
            lock_info = try_acquire_worker_lock(user_id, worker_phone)
            if lock_info is False:
                banned_phones.append(worker_phone)
                await _update_status(f"⛔️ Воркер `{worker_phone}` зайнятий іншим користувачем.")
                await asyncio.sleep(3)
                continue

        try:
            async with lock:
                proxy_config = None
                try:
                    proxy_config = db.get_proxy(worker_phone, user_id=user_id)
                except Exception:
                    pass

                dev_conf = get_device_config(worker_phone)
                worker = Client(
                    name=sess,
                    workdir=SESSIONS_DIR,
                    api_id=TDESKTOP_API_ID,
                    api_hash=TDESKTOP_API_HASH,
                    no_updates=True,
                    proxy=proxy_config,
                    device_model=dev_conf["model"],
                    system_version=dev_conf["system"],
                    app_version=dev_conf["app"],
                )

                messages_sent_by_this_worker = 0

                try:
                    await worker.connect()
                    await _update_status(
                        f"🔄 Воркер `{worker_phone}` підключився.\nШукаю модель: **{parse_model}** в @{target_bot}..."
                    )

                    await worker.send_message(target_bot, "/search")
                    await asyncio.sleep(2)

                    search_msg = None
                    async for m in worker.get_chat_history(target_bot, limit=8):
                        if getattr(m, "reply_markup", None):
                            search_msg = m
                            break

                    if search_msg:
                        await click_inline_btn(worker, search_msg, "Модель")
                        await asyncio.sleep(2)
                        async for m in worker.get_chat_history(target_bot, limit=6):
                            if await click_inline_btn(worker, m, parse_model):
                                break
                        await asyncio.sleep(2)

                        if parse_bg:
                            async for m in worker.get_chat_history(target_bot, limit=6):
                                if await click_inline_btn(worker, m, "Фон"):
                                    break
                            await asyncio.sleep(2)
                            async for m in worker.get_chat_history(target_bot, limit=6):
                                if await click_inline_btn(worker, m, parse_bg):
                                    break
                            await asyncio.sleep(2)

                        if parse_pattern:
                            async for m in worker.get_chat_history(target_bot, limit=6):
                                if await click_inline_btn(worker, m, "Узор"):
                                    break
                            await asyncio.sleep(2)
                            async for m in worker.get_chat_history(target_bot, limit=6):
                                if await click_inline_btn(worker, m, parse_pattern):
                                    break
                            await asyncio.sleep(2)

                        async for m in worker.get_chat_history(target_bot, limit=6):
                            if await click_inline_btn(worker, m, "Найти"):
                                break

                    await asyncio.sleep(6)

                    found_users = []
                    async for m in worker.get_chat_history(target_bot, limit=12):
                        t = getattr(m, "text", None)
                        if not t:
                            continue
                        found = re.findall(r"@([a-zA-Z0-9_]{5,32})", t)
                        for u in found:
                            uu = u.lower()
                            if uu != "pricenftbot" and uu not in found_users:
                                found_users.append(uu)

                    if not found_users:
                        await _update_status(
                            f"⚠️ Воркер `{worker_phone}` не знайшов людей за запитом **{parse_model}**. Пауза 5 хв..."
                        )
                        await asyncio.sleep(300)
                        continue

                    for target_user in found_users:
                        if db.is_pm_sent(user_id, target_user):
                            continue

                        await _update_status(f"📤 Воркер `{worker_phone}` готується писати -> @{target_user}")
                        await asyncio.sleep(random.randint(5, 10))

                        try:
                            user_info = await worker.get_users(target_user)
                            first_name = user_info.first_name or "привіт"

                            final_text = base_text.replace("{name}", first_name) if base_text else ""
                            if final_text:
                                try:
                                    if callable(parse_spintax):
                                        final_text = parse_spintax(final_text)
                                    final_text = mix_homoglyphs(final_text, 0.3)
                                except Exception:
                                    pass

                            try:
                                await worker.send_chat_action(user_info.id, enums.ChatAction.TYPING)
                            except Exception:
                                pass
                            await asyncio.sleep(random.randint(4, 8))

                            if photo:
                                send_photo_obj = photo
                                if callable(prepare_unique_photo_payload):
                                    try:
                                        send_photo_obj = await prepare_unique_photo_payload(worker, photo)
                                    except Exception:
                                        send_photo_obj = photo
                                if final_text:
                                    await worker.send_photo(user_info.id, send_photo_obj, caption=final_text)
                                else:
                                    await worker.send_photo(user_info.id, send_photo_obj)
                            elif final_text:
                                await worker.send_message(user_info.id, final_text)

                            db.mark_pm_sent(user_id, target_user)
                            messages_sent_by_this_worker += 1

                            await _update_status(
                                f"✅ Відправлено -> @{target_user}\nВсього від цього воркера: {messages_sent_by_this_worker}"
                            )

                            if messages_sent_by_this_worker >= 15:
                                try:
                                    db.execute_write(
                                        "UPDATE accounts SET next_action_time=? WHERE phone=? AND user_id=?",
                                        (int(time.time()) + 86400, worker_phone, user_id),
                                    )
                                except Exception:
                                    pass
                                break

                            if messages_sent_by_this_worker % 5 == 0:
                                pause = random.randint(180, 300)
                                await _update_status(
                                    f"☕️ Відправлено {messages_sent_by_this_worker}. Перекур воркера {pause}с..."
                                )
                                await asyncio.sleep(pause)
                            else:
                                await asyncio.sleep(random.randint(45, 90))

                        except Exception as e:
                            err_msg = str(e).upper()
                            if "USER_RESTRICTED" in err_msg or "USER_BANNED" in err_msg or "PEER_FLOOD" in err_msg:
                                try:
                                    db.execute_write(
                                        "UPDATE accounts SET role='reserve', status='restricted' WHERE phone=? AND user_id=?",
                                        (worker_phone, user_id),
                                    )
                                except Exception:
                                    pass

                                banned_phones.append(worker_phone)
                                try:
                                    await admin_app.send_message(
                                        user_id,
                                        f"🚨 Воркер `{worker_phone}` зловив СпамБлок в ПП і був відключений.",
                                    )
                                except Exception:
                                    pass
                                break
                            if "FLOOD_WAIT" in err_msg:
                                wait_time = int(getattr(e, "value", 300))
                                try:
                                    db.execute_write(
                                        "UPDATE accounts SET status='floodwait', next_action_time=? WHERE phone=? AND user_id=?",
                                        (int(time.time()) + wait_time, worker_phone, user_id),
                                    )
                                except Exception:
                                    pass
                                break

                            terminal_user_errors = (
                                "USERNAME_INVALID",
                                "USER_ID_INVALID",
                                "PEER_ID_INVALID",
                                "INPUT_USER_DEACTIVATED",
                                "USER_DEACTIVATED",
                                "USER_NOT_MUTUAL_CONTACT",
                            )
                            if any(marker in err_msg for marker in terminal_user_errors):
                                db.mark_pm_sent(user_id, target_user)

                except FloodWait as e:
                    wait_time = int(getattr(e, "value", 300))
                    try:
                        db.execute_write(
                            "UPDATE accounts SET status='floodwait', next_action_time=? WHERE phone=? AND user_id=?",
                            (int(time.time()) + wait_time, worker_phone, user_id),
                        )
                    except Exception:
                        pass

                except Exception:
                    await asyncio.sleep(10)

                finally:
                    try:
                        await worker.disconnect()
                    except Exception:
                        pass
        finally:
            if callable(release_worker_lock):
                try:
                    release_worker_lock(user_id, lock_info)
                except Exception:
                    pass

    await _update_status("🏁 **Процес розсилки в ПП повністю зупинено.**")

import asyncio
import re

from pyrogram import Client
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton


async def run_nft_scraper(
    *,
    admin_app,
    db,
    user_id,
    p_id,
    msg_id,
    get_device_config,
    get_session_lock,
    SESSIONS_DIR,
    TDESKTOP_API_ID,
    TDESKTOP_API_HASH,
    pm_parser_kb,
):
    row = db.cursor.execute(
        "SELECT parse_model, parse_bg, parse_pattern, name FROM folders WHERE id=?",
        (p_id,),
    ).fetchone()
    if not row:
        try:
            await admin_app.edit_message_text(user_id, msg_id, "❌ Проєкт не знайдено.")
        except Exception:
            pass
        return

    model, bg, pattern, proj_name = row[0], row[1], row[2], row[3]

    workers = db.get_folder_accounts_filtered(p_id, only_core=True)
    if not workers:
        try:
            await admin_app.edit_message_text(
                user_id,
                msg_id,
                "❌ Немає активних воркерів для парсингу!",
                reply_markup=pm_parser_kb(db, p_id),
            )
        except Exception:
            pass
        return

    phone = workers[0][0]
    sess = f"session_{user_id}_{phone.replace('+', '')}"
    lock = get_session_lock(sess)

    target_bot = "PriceNFTbot"

    async with lock:
        proxy_config = None
        try:
            proxy_config = db.get_proxy(phone)
        except Exception:
            pass

        dev_conf = get_device_config(phone)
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

        async def click_button_by_text(msg, target_text):
            if not msg or not msg.reply_markup or not hasattr(msg.reply_markup, "inline_keyboard"):
                return False
            for row_kb in msg.reply_markup.inline_keyboard:
                for btn in row_kb:
                    if target_text.lower() in getattr(btn, "text", "").lower():
                        try:
                            await worker.request_callback_answer(
                                msg.chat.id,
                                msg.id,
                                callback_data=btn.callback_data,
                            )
                            return True
                        except Exception:
                            return False
            return False

        try:
            try:
                await admin_app.edit_message_text(
                    user_id,
                    msg_id,
                    f"🔄 Воркер `{phone}` працює...\nВідправляю /search...",
                )
            except Exception:
                pass

            await worker.connect()
            await worker.send_message(target_bot, "/search")
            await asyncio.sleep(2)

            search_msg = None
            async for m in worker.get_chat_history(target_bot, limit=6):
                if m.reply_markup:
                    search_msg = m
                    break

            if not search_msg:
                raise Exception("Бот не надіслав меню з кнопками.")

            if model:
                try:
                    await admin_app.edit_message_text(user_id, msg_id, f"🔄 Вибираю модель: {model}...")
                except Exception:
                    pass
                await click_button_by_text(search_msg, "Модель")
                await asyncio.sleep(2)
                async for m in worker.get_chat_history(target_bot, limit=2):
                    await click_button_by_text(m, model)
                    break
                await asyncio.sleep(1)

            if bg:
                try:
                    await admin_app.edit_message_text(user_id, msg_id, f"🔄 Вибираю фон: {bg}...")
                except Exception:
                    pass
                async for m in worker.get_chat_history(target_bot, limit=2):
                    await click_button_by_text(m, "Фон")
                    break
                await asyncio.sleep(2)
                async for m in worker.get_chat_history(target_bot, limit=2):
                    await click_button_by_text(m, bg)
                    break
                await asyncio.sleep(1)

            if pattern:
                try:
                    await admin_app.edit_message_text(user_id, msg_id, f"🔄 Вибираю узор: {pattern}...")
                except Exception:
                    pass
                async for m in worker.get_chat_history(target_bot, limit=2):
                    await click_button_by_text(m, "Узор")
                    break
                await asyncio.sleep(2)
                async for m in worker.get_chat_history(target_bot, limit=2):
                    await click_button_by_text(m, pattern)
                    break
                await asyncio.sleep(1)

            try:
                await admin_app.edit_message_text(user_id, msg_id, "🔍 Тисну кнопку 'Найти' і збираю результати...")
            except Exception:
                pass

            async for m in worker.get_chat_history(target_bot, limit=2):
                await click_button_by_text(m, "Найти")
                break

            await asyncio.sleep(5)

            found_users = set()
            async for m in worker.get_chat_history(target_bot, limit=15):
                if not m.text:
                    continue
                usernames = re.findall(r"@([a-zA-Z0-9_]{5,32})", m.text)
                links = re.findall(r"t\.me/([a-zA-Z0-9_]{5,32})", m.text)
                for u in usernames + links:
                    if u.lower() != "pricenftbot":
                        found_users.add(u)

            if not found_users:
                try:
                    await admin_app.edit_message_text(
                        user_id,
                        msg_id,
                        "⚠️ Результатів не знайдено. Перевір правильність введених назв.",
                        reply_markup=pm_parser_kb(db, p_id),
                    )
                except Exception:
                    pass
                return

            added = 0
            for u in found_users:
                try:
                    if hasattr(db, "add_pm_lead") and db.add_pm_lead(p_id, u):
                        added += 1
                except Exception:
                    pass

            try:
                await admin_app.edit_message_text(
                    user_id,
                    msg_id,
                    (
                        f"✅ **Парсинг завершено!**\n\n"
                        f"📁 Проєкт: `{proj_name}`\n"
                        f"🎯 Знайдено людей: **{len(found_users)}**\n"
                        f"🆕 Нових у базі: **{added}**\n\n"
                        f"Перейди в «База юзерів», щоб побачити їх."
                    ),
                    reply_markup=InlineKeyboardMarkup(
                        [[InlineKeyboardButton("🔙 До Проєкту", callback_data=f"proj:menu:{p_id}")]]
                    ),
                )
            except Exception:
                pass

        except Exception as e:
            try:
                await admin_app.edit_message_text(
                    user_id,
                    msg_id,
                    f"❌ Помилка парсингу: {e}",
                    reply_markup=pm_parser_kb(db, p_id),
                )
            except Exception:
                pass
        finally:
            try:
                await worker.disconnect()
            except Exception:
                pass

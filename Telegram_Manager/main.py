import asyncio
import logging
import sqlite3

# Fix for Pyrogram import error in Python 3.10+ where no loop exists yet
try:
    asyncio.get_event_loop()
except RuntimeError:
    asyncio.set_event_loop(asyncio.new_event_loop())

from pyrogram import idle
from modules.admin_bot import admin_app, restore_group_engines_on_startup
from pyrogram.errors import FloodWait
import core.config as cfg

logging.getLogger("pyrogram").setLevel(logging.WARNING)
logging.getLogger("pyrogram.session.session").setLevel(logging.WARNING)
logging.getLogger("asyncio").setLevel(logging.ERROR)

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')

async def main():
    print("🚀 Запускаємо Адмін-бота...")
    try:
        print(f"ℹ️ config: {getattr(cfg, '__file__', None)}")
        print(f"ℹ️ LOG_CHANNEL_ID: {getattr(cfg, 'LOG_CHANNEL_ID', None)}")
        print(f"ℹ️ LOG_CHANNEL_INVITE: {getattr(cfg, 'LOG_CHANNEL_INVITE', None)}")
    except Exception:
        pass

    while True:
        try:
            await admin_app.start()
            break
        except FloodWait as e:
            wait_s = int(getattr(e, "value", 0) or 0)
            if wait_s <= 0:
                wait_s = 30
            print(f"⏳ FloodWait на старті бота: {wait_s}s")
            await asyncio.sleep(wait_s + 2)
        except sqlite3.OperationalError as e:
            if "database is locked" in str(e).lower():
                print("⛔ admin_bot.session зайнята іншим процесом. Зупини інший інстанс бота і запусти знову.")
                return
            raise
    
    me = await admin_app.get_me()
    print(f"✅ Бот запущений успішно: @{me.username}")

    try:
        await restore_group_engines_on_startup()
    except Exception as e:
        print(f"⚠️ Restore engines error: {e}")
    
    await idle()
    
    await admin_app.stop()
    print("😴 Бот вимкнений.")

if __name__ == "__main__":
    loop = asyncio.get_event_loop()
    loop.run_until_complete(main())



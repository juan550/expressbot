import asyncio
from pyrogram import Client
from pyrogram.errors import FloodWait, BadRequest
from core.config import API_ID, API_HASH

async def debug_auth():
    print("🛠 ЗАПУСК РУЧНОГО ТЕСТУ...")
    
    # 1. Питаємо номер
    phone = input("Введи номер телефону (з +380...): ").strip()
    
    print(f"🔄 Спроба підключення для номеру {phone}...")

    # Створюємо тимчасову сесію для тесту
    client = Client(
        name=f"debug_session_{phone.replace('+', '')}",
        api_id=API_ID,
        api_hash=API_HASH,
        workdir="data/sessions" # Кладемо туди ж, де і інші
    )

    await client.connect()
    print("✅ З'єднання з сервером встановлено.")

    try:
        print("📨 Відправляю запит на код (send_code)...")
        
        # Спробуємо примусово надіслати код (спочатку в додаток, потім СМС)
        sent_code = await client.send_code(phone)
        
        print(f"✅ УСПІХ! Telegram прийняв запит.")
        print(f"Тип коду: {sent_code.type}") # sms, app, call?
        print(f"Хеш коду: {sent_code.phone_code_hash}")
        
        # 2. Якщо код пішов - питаємо його
        code = input("✍️ Введи код, який прийшов: ")
        
        try:
            await client.sign_in(phone, sent_code.phone_code_hash, code)
            me = await client.get_me()
            print(f"🎉 АВТОРИЗАЦІЯ ПРОЙШЛА! Привіт, {me.first_name}")
        except Exception as e:
            print(f"❌ Помилка при вводі коду: {e}")

    except FloodWait as e:
        print(f"🚫 FLOOD WAIT! Telegram каже почекати {e.value} секунд.")
        print("Це означає, що ти занадто часто пробував увійти.")
    except BadRequest as e:
        print(f"❌ BAD REQUEST: {e}")
        print("Можливо, номер заблоковано або введено неправильно.")
    except Exception as e:
        print(f"⚠️ НЕВІДОМА ПОМИЛКА: {type(e)}")
        print(e)
    finally:
        await client.disconnect()
        print("🏁 Тест завершено.")

if __name__ == "__main__":
    asyncio.run(debug_auth())
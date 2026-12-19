# main.py
import os
import asyncio
import sqlite3
from datetime import datetime, timedelta
from baleropy import Bot, Dispatcher, F
from baleropy.filters import CommandStart
from baleropy.types import Message

TOKEN = os.environ["BALE_TOKEN"]

PRONUNCIATION = {
    "таможня": "تاموجنيا (گمرک)",
    "декларация": "دِكلاراتسيا (اظهارنامه)",
    "пошлина": "پوشلينا (عوارض گمرکی)",
    "контейнер": "كانتِينِر (کانتینر)",
    "коносамент": "كونوسامِنت (بارنامه دریایی)",
    "фрахт": "فرَخت (کرایه حمل)",
    "скидка": "سكيدكا (تخفیف)",
    "поставка": "پاستافكا (تحویل)",
    "груз": "گروز (محموله)",
    "отгрузка": "آتروگسكا (ارسال کالا)",
}

FREE_LIMIT = 3  # عدد الكلمات المسموحة في الوضع المجاني

# ---------- قاعدة البيانات ----------
DB_PATH = os.environ.get("DATABASE_PATH", "bot.db")

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            trial_start TEXT,
            is_paid INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()

def get_user(user_id: int):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT trial_start, is_paid FROM users WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    conn.close()
    return row

def create_user(user_id: int):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    now = datetime.now().isoformat()
    c.execute("INSERT OR IGNORE INTO users (user_id, trial_start) VALUES (?, ?)", (user_id, now))
    conn.commit()
    conn.close()

def is_pro(user_id: int) -> bool:
    row = get_user(user_id)
    if not row:
        return False
    trial_start, is_paid = row
    if is_paid:
        return True
    if trial_start:
        start = datetime.fromisoformat(trial_start)
        return datetime.now() < start + timedelta(days=3)
    return False

# ---------- البوت ----------
dp = Dispatcher()

@dp.message(CommandStart())
async def start(message: Message):
    uid = message.from_user.id
    create_user(uid)
    if is_pro(uid):
        await message.answer(
            "🎁 شما ۳ روز اشتراک Pro رایگان دارید!\n"
            "هر کلمهٔ روسی را بفرستید تا تلفظ فارسی آن را ببینید.\n"
            "مثال: таможня"
        )
    else:
        await message.answer(
            "⚠️ اشتراک Pro شما تمام شده است.\n"
            f"در نسخهٔ رایگان فقط {FREE_LIMIT} کلمه در روز می‌توانید ببینید.\n"
            "برای فعال‌سازی Pro، /pro را بزنید."
        )

@dp.message(F.text == "/pro")
async def pro(message: Message):
    await message.answer(
        "💎 برای فعال‌سازی اشتراک Pro (ماهانه) از دستور /buy استفاده کنید.\n"
        "یا منتظر بمانید — به‌زودی درگاه پرداخت اضافه می‌شود."
    )

@dp.message(F.text)
async def pronounce(message: Message):
    uid = message.from_user.id
    create_user(uid)
    word = message.text.strip().lower()

    if word not in PRONUNCIATION:
        await message.reply(
            "این کلمه در فرهنگ اولیه نیست.\n"
            "کلمات موجود: " + "، ".join(PRONUNCIATION.keys())
        )
        return

    if not is_pro(uid):
        # وضعیت مجانی: نیاز به شمارش مصرف
        # (برای سادگی، اینجا فقط یک پیام راهنما می‌دهیم؛ شمارش دقیق در گام بعدی)
        await message.reply(
            f"🔒 در نسخهٔ رایگان فقط {FREE_LIMIT} کلمه در دسترس است.\n"
            "برای دسترسی کامل، /pro را بزنید.\n\n"
            f"🔊 تلفظ: {PRONUNCIATION[word]}"
        )
    else:
        await message.reply(f"🔊 تلفظ فارسی: {PRONUNCIATION[word]}")

if __name__ == "__main__":
    init_db()
    asyncio.run(dp.start_polling(Bot(TOKEN), skip_updates=True))

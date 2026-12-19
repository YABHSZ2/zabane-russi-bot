# main.py
import os
import asyncio
import sqlite3
from datetime import datetime, timedelta, date
from baleropy import Bot, Dispatcher, F
from baleropy.filters import CommandStart
from baleropy.types import Message

TOKEN = os.environ["BALE_TOKEN"]
DB_PATH = os.environ.get("DATABASE_PATH", "/data/bot.db")
TRIAL_DAYS = int(os.environ.get("TRIAL_DAYS", "3"))
FREE_LIMIT = int(os.environ.get("FREE_LIMIT", "3"))
ALLOWED_USERS = [
    int(x) for x in os.environ.get("ALLOWED_USERS", "").split(",") if x.strip().isdigit()
]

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

# ---------- قاعدة البيانات ----------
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
    c.execute("""
        CREATE TABLE IF NOT EXISTS daily_usage (
            user_id INTEGER,
            day TEXT,
            count INTEGER DEFAULT 0,
            PRIMARY KEY (user_id, day)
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
    c.execute(
        "INSERT OR IGNORE INTO users (user_id, trial_start) VALUES (?, ?)",
        (user_id, datetime.now().isoformat()),
    )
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
        return datetime.now() < datetime.fromisoformat(trial_start) + timedelta(days=TRIAL_DAYS)
    return False

def trial_days_left(user_id: int) -> int:
    row = get_user(user_id)
    if not row or row[1]:
        return 0
    if not row[0]:
        return 0
    end = datetime.fromisoformat(row[0]) + timedelta(days=TRIAL_DAYS)
    diff = (end - datetime.now()).days
    return max(0, diff)

def get_usage(user_id: int) -> int:
    today = date.today().isoformat()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT count FROM daily_usage WHERE user_id = ? AND day = ?", (user_id, today))
    row = c.fetchone()
    conn.close()
    return row[0] if row else 0

def inc_usage(user_id: int):
    today = date.today().isoformat()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "INSERT INTO daily_usage (user_id, day, count) VALUES (?, ?, 1) "
        "ON CONFLICT(user_id, day) DO UPDATE SET count = count + 1",
        (user_id, today),
    )
    conn.commit()
    conn.close()

# ---------- البوت ----------
dp = Dispatcher()

def is_allowed(user_id: int) -> bool:
    if not ALLOWED_USERS:
        return True
    return user_id in ALLOWED_USERS

@dp.message(CommandStart())
async def start(message: Message):
    uid = message.from_user.id
    if not is_allowed(uid):
        await message.answer("⛔️ هذا البوت خاص بالتجار المدعوين فقط.")
        return
    create_user(uid)
    if is_pro(uid):
        left = trial_days_left(uid)
        await message.answer(
            f"🎁 شما اشتراک Pro فعال دارید ({left} روز باقی‌مانده).\n"
            "هر کلمهٔ روسی را بفرستید تا تلفظ فارسی آن را ببینید.\n"
            "مثال: таможня"
        )
    else:
        await message.answer(
            "⚠️ اشتراک Pro شما تمام شده است.\n"
            f"در نسخهٔ رایگان فقط {FREE_LIMIT} کلمه در روز می‌توانید ببینید.\n"
            "برای فعال‌سازی Pro، /pro را بزنید."
        )

@dp.message(F.text == "/status")
async def status(message: Message):
    uid = message.from_user.id
    if not is_allowed(uid):
        return
    create_user(uid)
    if is_pro(uid):
        await message.reply(f"✅ وضعیت: Pro\n🎁 روزهای باقی‌مانده: {trial_days_left(uid)}")
    else:
        used = get_usage(uid)
        await message.reply(f"🆓 وضعیت: مجانی\n📊 مصرف امروز: {used}/{FREE_LIMIT}")

@dp.message(F.text == "/pro")
async def pro(message: Message):
    uid = message.from_user.id
    if not is_allowed(uid):
        return
    await message.answer(
        "💎 اشتراک Pro:\n"
        "• دسترسی نامحدود به همهٔ کلمات تجاری\n"
        "• تمرین تلفظ و محاکات با هوش مصنوعی\n"
        "• سناریوهای گمرک، حمل و نقل و مذاکره\n\n"
        "برای خرید به‌زودی درگاه پرداخت اضافه می‌شود."
    )

@dp.message(F.text)
async def pronounce(message: Message):
    uid = message.from_user.id
    if not is_allowed(uid):
        await message.answer("⛔️ هذا البوت خاص بالتجار المدعوين فقط.")
        return
    create_user(uid)
    word = message.text.strip().lower()

    if word not in PRONUNCIATION:
        await message.reply(
            "این کلمه در فرهنگ اولیه نیست.\n"
            "کلمات موجود: " + "، ".join(PRONUNCIATION.keys())
        )
        return

    if is_pro(uid):
        await message.reply(f"🔊 تلفظ فارسی: {PRONUNCIATION[word]}")
        return

    used = get_usage(uid)
    if used >= FREE_LIMIT:
        await message.reply(
            f"🔒 سهمیهٔ رایگان امروز تمام شد ({FREE_LIMIT}/{FREE_LIMIT}).\n"
            "برای دسترسی نامحدود /pro را بزنید."
        )
        return

    inc_usage(uid)
    remaining = FREE_LIMIT - used - 1
    await message.reply(
        f"🔊 تلفظ فارسی: {PRONUNCIATION[word]}\n"
        f"🆓 باقی‌ماندهٔ امروز: {remaining}/{FREE_LIMIT}"
    )

if __name__ == "__main__":
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    init_db()
    asyncio.run(dp.start_polling(Bot(TOKEN), skip_updates=True))
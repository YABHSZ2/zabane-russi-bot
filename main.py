# main.py
import os
import asyncio
import sqlite3
import hashlib
from datetime import datetime, timedelta, date
from baleropy import Bot, Dispatcher, F
from baleropy.filters import CommandStart
from baleropy.types import Message
from openai import AsyncOpenAI

# ---------- الإعدادات ----------
TOKEN = os.environ["BALE_TOKEN"]
DB_PATH = os.environ.get("DATABASE_PATH", "/data/bot.db")
TRIAL_DAYS = int(os.environ.get("TRIAL_DAYS", "3"))
FREE_LIMIT = int(os.environ.get("FREE_LIMIT", "3"))

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gemini-3.5-flash")
OPENAI_BASE_URL = os.environ.get(
    "OPENAI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/"
).strip()

client = AsyncOpenAI(
    api_key=GEMINI_API_KEY or "missing",
    base_url=OPENAI_BASE_URL if OPENAI_BASE_URL else None,
)

# ---------- القاموس السريع ----------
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

# ---------- تعليمات المساعد ----------
SYSTEM_PROMPT = (
    "تو یک مرافق و مساعد شخصی برای تاجران ایرانی هستی که با شرکت‌های تولیدی و "
    "حمل و نقل بین‌المللی روسیه کار می‌کنند.\n"
    "لحن تو صمیمی، حرفه‌ای و راهنماست — مثل یک مشاور تجاری که همیشه در دسترس است.\n\n"
    "وظایف:\n"
    "1. ترجمهٔ کلمات و جملات روسی به فارسی و برعکس.\n"
    "2. نوشتن تلفظ روسی با حروف فارسی (نه لاتین، نه سیریلیک) — همیشه در خطی جدا با 🔉.\n"
    "3. توضیح اصطلاحات گمرک، حمل و نقل، بارنامه، فاکتور، INCOTERMS و مذاکره.\n"
    "4. اگر تاجر جمله‌ای فارسی فرستاد و خواست به روسی بگوید، ترجمه + تلفظ فارسی بده.\n"
    "5. پاسخ کوتاه و کاربردی (حداکثر ۶ خط) مگر اینکه کاربر توضیح بیشتری خواست.\n\n"
    "نمونهٔ تلفظ:\n"
    "таможня → تاموجنيا\n"
    "декларация → دِكلاراتسيا\n"
    "коносамент → كونوسامِنت\n"
    "пошлина → پوشلينا\n\n"
    "همیشه به فارسی پاسخ بده."
)

# ---------- ذاكرة المحادثة ----------
chat_history: dict[int, list[dict]] = {}
MAX_HISTORY = 10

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
    c.execute("""
        CREATE TABLE IF NOT EXISTS meta (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)
    conn.commit()
    conn.close()

def get_user(user_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT trial_start, is_paid FROM users WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    conn.close()
    return row

def create_user(user_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "INSERT OR IGNORE INTO users (user_id, trial_start) VALUES (?, ?)",
        (user_id, datetime.now().isoformat()),
    )
    conn.commit()
    conn.close()

def is_pro(user_id):
    row = get_user(user_id)
    if not row:
        return False
    trial_start, is_paid = row
    if is_paid:
        return True
    if trial_start:
        return datetime.now() < datetime.fromisoformat(trial_start) + timedelta(days=TRIAL_DAYS)
    return False

def trial_days_left(user_id):
    row = get_user(user_id)
    if not row or row[1] or not row[0]:
        return 0
    end = datetime.fromisoformat(row[0]) + timedelta(days=TRIAL_DAYS)
    return max(0, (end - datetime.now()).days)

def get_usage(user_id):
    today = date.today().isoformat()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT count FROM daily_usage WHERE user_id = ? AND day = ?", (user_id, today))
    row = c.fetchone()
    conn.close()
    return row[0] if row else 0

def inc_usage(user_id):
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

def get_meta(key):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT value FROM meta WHERE key = ?", (key,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else None

def set_meta(key, value):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, value))
    conn.commit()
    conn.close()

def get_all_users():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT user_id FROM users")
    rows = c.fetchall()
    conn.close()
    return [r[0] for r in rows]

# ---------- إشعار التحديث التلقائي ----------
def get_version_hash():
    try:
        with open(__file__, "rb") as f:
            return hashlib.md5(f.read()).hexdigest()
    except Exception:
        return "unknown"

async def broadcast_update(bot):
    # --- تصفير اختياري لمرة واحدة عبر متغير البيئة RESET_VERSION ---
    if os.environ.get("RESET_VERSION", "").strip() and get_meta("reset_done") != "1":
        set_meta("version_counter", "0")
        set_meta("last_version", "")
        set_meta("reset_done", "1")
        print("[broadcast] version counter reset to 0 (one-time)")

    current = get_version_hash()
    last = get_meta("last_version")
    if last == current:
        return

    counter = int(get_meta("version_counter") or "0") + 1
    set_meta("version_counter", str(counter))
    set_meta("last_version", current)

    version_str = f"1.0.{counter}"
    users = get_all_users()
    if not users:
        print(f"[broadcast] v{version_str} set (no users yet)")
        return

    date_str = date.today().isoformat()
    msg = (
        f"📢 به‌روزرسانی جدید ربات\n"
        f"🗓 تاریخ: {date_str}\n"
        f"🔖 نسخه: {version_str}"
    )
    sent = 0
    for uid in users:
        try:
            await bot.send_message(chat_id=uid, text=msg)
            sent += 1
            await asyncio.sleep(0.05)
        except Exception as e:
            print(f"[broadcast] failed {uid}: {e}")
    print(f"[broadcast] v{version_str} sent to {sent}/{len(users)}")

# ---------- استدعاء المساعد ----------
async def ask_ai(user_id: int, user_text: str) -> str:
    if not GEMINI_API_KEY:
        return "⚠️ مساعد هوشمند هنوز فعال نشده است (کلید Gemini تنظیم نشده)."
    history = chat_history.get(user_id, [])
    messages = (
        [{"role": "system", "content": SYSTEM_PROMPT}]
        + history
        + [{"role": "user", "content": user_text}]
    )
    try:
        response = await client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=messages,
            temperature=0.4,
            max_tokens=450,
        )
        reply = response.choices[0].message.content.strip()
    except Exception as e:
        return f"⚠️ خطا در ارتباط با مساعد: {str(e)[:160]}"

    history.append({"role": "user", "content": user_text})
    history.append({"role": "assistant", "content": reply})
    if len(history) > MAX_HISTORY * 2:
        history = history[-MAX_HISTORY * 2:]
    chat_history[user_id] = history
    return reply

# ---------- البوت ----------
dp = Dispatcher()

@dp.message(CommandStart())
async def start(message: Message):
    uid = message.from_user.id
    create_user(uid)
    if is_pro(uid):
        await message.answer(
            f"🎁 خوش آمدید! اشتراک Pro شما فعال است ({trial_days_left(uid)} روز باقی‌مانده).\n\n"
            "🤖 من مرافق و مساعد شخصی شما هستم.\n"
            "هر کلمه یا جملهٔ روسی بفرستید — ترجمه، تلفظ فارسی و توضیح می‌گیرید.\n"
            "یا هر سؤال تجاری به فارسی بپرسید.\n\n"
            "مثال: таможня"
        )
    else:
        await message.answer(
            "⚠️ اشتراک Pro شما تمام شده است.\n"
            f"در نسخهٔ رایگان فقط {FREE_LIMIT} درخواست در روز مجاز است.\n\n"
            "برای فعال‌سازی Pro: /pro"
        )

@dp.message(F.text == "/status")
async def status(message: Message):
    uid = message.from_user.id
    create_user(uid)
    if is_pro(uid):
        await message.reply(f"✅ Pro — {trial_days_left(uid)} روز باقی‌مانده")
    else:
        await message.reply(f"🆓 رایگان — مصرف امروز: {get_usage(uid)}/{FREE_LIMIT}")

@dp.message(F.text == "/pro")
async def pro(message: Message):
    uid = message.from_user.id
    create_user(uid)
    await message.answer(
        "💎 اشتراک Pro:\n"
        "• دسترسی نامحدود به مساعد هوشمند\n"
        "• ترجمه و تلفظ فارسی همهٔ اصطلاحات تجاری\n"
        "• سناریوهای گمرک، حمل و نقل و مذاکره (به‌زودی)\n\n"
        "درگاه پرداخت به‌زودی اضافه می‌شود."
    )

@dp.message(F.text == "/reset")
async def reset(message: Message):
    uid = message.from_user.id
    chat_history.pop(uid, None)
    await message.reply("🔄 حافظهٔ گفتگو پاک شد.")

@dp.message(F.text)
async def handle(message: Message):
    uid = message.from_user.id
    create_user(uid)
    text = message.text.strip()
    word = text.lower()

    if word in PRONUNCIATION:
        if is_pro(uid):
            await message.reply(f"🔊 تلفظ فارسی: {PRONUNCIATION[word]}")
            return
        used = get_usage(uid)
        if used >= FREE_LIMIT:
            await message.reply(
                f"🔒 سهمیهٔ رایگان امروز تمام شد ({FREE_LIMIT}/{FREE_LIMIT}).\n/pro"
            )
            return
        inc_usage(uid)
        await message.reply(
            f"🔊 تلفظ فارسی: {PRONUNCIATION[word]}\n"
            f"🆓 باقی‌ماندهٔ امروز: {FREE_LIMIT - used - 1}/{FREE_LIMIT}"
        )
        return

    if not is_pro(uid):
        used = get_usage(uid)
        if used >= FREE_LIMIT:
            await message.reply(
                f"🔒 سهمیهٔ رایگان امروز تمام شد ({FREE_LIMIT}/{FREE_LIMIT}).\n"
                "برای دسترسی نامحدود به مساعد هوشمند: /pro"
            )
            return
        inc_usage(uid)

    reply = await ask_ai(uid, text)
    await message.reply(reply)

async def run():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    init_db()
    bot = Bot(TOKEN)
    await broadcast_update(bot)
    await dp.start_polling(bot, skip_updates=True)

if __name__ == "__main__":
    asyncio.run(run())
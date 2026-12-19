# main.py
import os
import asyncio
import sqlite3
import hashlib
import random
from datetime import datetime, timedelta, date
from baleropy import Bot, Dispatcher, F
from baleropy.filters import CommandStart
from baleropy.types import (
    Message, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton
)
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

# ---------- الدروس ----------
LESSONS_DATA = {
    "factory": {
        "name": "🏭 کارخانه و تولید",
        "cards": [
            ("завод", "زاوُد", "کارخانه", "Наш завод производит оборудование.", "کارخانهٔ ما تجهیزات تولید می‌کند."),
            ("производство", "پْرایزوُدستُوا", "تولید", "Производство растёт каждый год.", "تولید هر سال رشد می‌کند."),
            ("заказ", "زاکاز", "سفارش", "Мы получили большой заказ.", "سفارش بزرگی دریافت کردیم."),
            ("качество", "کاچِستُوا", "کیفیت", "Качество продукции высокое.", "کیفیت محصولات بالاست."),
            ("срок поставки", "سْرُک پاستافکی", "مهلت تحویل", "Срок поставки — две недели.", "مهلت تحویل دو هفته است."),
            ("образец", "اُبرازِتس", "نمونه", "Пришлите образец товара.", "نمونهٔ کالا را بفرستید."),
            ("партия", "پارتیا", "دسته/محموله", "Партия товара уже готова.", "محموله آماده است."),
        ],
    },
    "client": {
        "name": "👤 مشتری و مذاکره",
        "cards": [
            ("клиент", "کلیئِنت", "مشتری", "Клиент хочет скидку.", "مشتری تخفیف می‌خواهد."),
            ("цена", "تسِنا", "قیمت", "Цена слишком высокая.", "قیمت خیلی بالاست."),
            ("скидка", "اسکیدکا", "تخفیف", "Мы даём скидку ۱۰ درصد.", "ما ۱۰ درصد تخفیف می‌دهیم."),
            ("договор", "داگاوُر", "قرارداد", "Подпишем договор сегодня.", "قرارداد را امروز امضا کنیم."),
            ("условия", "اُسلوُویا", "شرایط", "Условия оплаты — предоплата.", "شرایط پرداخت پیش‌پرداخت است."),
            ("оплата", "اُپلاتا", "پرداخت", "Оплата прошла успешно.", "پرداخت با موفقیت انجام شد."),
            ("предоплата", "پْرِداپلاتا", "پیش‌پرداخت", "Нужна предоплата ۳۰ درصد.", "پیش‌پرداخت ۳۰ درصد لازم است."),
        ],
    },
    "shop": {
        "name": "🏪 فروشگاه و خرده‌فروشی",
        "cards": [
            ("магазин", "مَگازین", "فروشگاه", "Магазин открывается в ۹ صبح.", "فروشگاه ساعت ۹ صبح باز می‌شود."),
            ("товар", "تاواَر", "کالا", "Этот товар пользуется спросом.", "این کالا پرطرفدار است."),
            ("витрина", "ویترینا", "ویترین", "Разместите товар на витрине.", "کالا را در ویترین بگذارید."),
            ("склад", "اسکلاد", "انبار", "На складе осталось мало товара.", "در انبار کالای کمی مانده."),
            ("упаковка", "اوپاکوفکا", "بسته‌بندی", "Упаковка должна быть прочной.", "بسته‌بندی باید محکم باشد."),
            ("розница", "روزنیتسا", "خرده‌فروشی", "Мы продаём в розницу.", "ما خرده‌فروشی می‌کنیم."),
            ("опт", "اُپت", "عمده‌فروشی", "Цены на опт ниже.", "قیمت‌های عمده پایین‌تر است."),
        ],
    },
    "customs": {
        "name": "🛃 گمرک",
        "cards": [
            ("таможня", "تاموجنیا", "گمرک", "Груз задержан на таможне.", "محموله در گمرک متوقف شده."),
            ("декларация", "دِکلاراتسیا", "اظهارنامه", "Заполните таможенную декларацию.", "اظهارنامهٔ گمرکی را پر کنید."),
            ("пошлина", "پوشلینا", "عوارض گمرکی", "Пошлина составляет ۱۵ درصد.", "عوارض گمرکی ۱۵ درصد است."),
            ("код ТН ВЭД", "کُد تِ اِن وِ اِد", "کد HS", "Укажите код ТН ВЭД.", "کد HS را وارد کنید."),
            ("досмотр", "داسموتْر", "بازرسی", "Таможенный досмотр назначен.", "بازرسی گمرکی تعیین شده."),
            ("сертификат", "سِرتیفیکات", "گواهی", "Нужен сертификат соответствия.", "گواهی انطباق لازم است."),
        ],
    },
    "shipping": {
        "name": "🚢 حمل و نقل بین‌المللی",
        "cards": [
            ("доставка", "داستافکا", "تحویل", "Доставка занимает ۱۰ дней.", "تحویل ۱۰ روز طول می‌کشد."),
            ("контейнер", "کانتینِر", "کانتینر", "Контейнер уже в порту.", "کانتینر در بندر است."),
            ("коносамент", "کونوسامِنت", "بارنامهٔ دریایی", "Подтвердите коносамент.", "بارنامه را تأیید کنید."),
            ("фрахт", "فْرَخت", "کرایهٔ حمل", "Стоимость фрахта выросла.", "هزینهٔ کرایه بالا رفته."),
            ("порт", "پُرت", "بندر", "Порт Новороссийск закрыт.", "بندر نووروسیسک بسته است."),
            ("срок доставки", "سْرُک داستافکی", "زمان تحویل", "Срок доставки — месяц.", "زمان تحویل یک ماه است."),
        ],
    },
    "payment": {
        "name": "💳 پرداخت و امور مالی",
        "cards": [
            ("оплата", "اُپلاتا", "پرداخت", "Оплата по счёту.", "پرداخت طبق فاکتور."),
            ("счёт", "شُت", "فاکتور", "Выставьте счёт на ۱۰ هزار دلار.", "فاکتور ۱۰ هزار دلاری صادر کنید."),
            ("валюта", "وَلیوتا", "ارز", "В какой валюте оплата?", "پرداخت به چه ارزی است؟"),
            ("банк", "بانک", "بانک", "Банк подтвердил перевод.", "بانک حواله را تأیید کرد."),
            ("перевод", "پِرِوُد", "حواله", "Перевод займёт ۲ дня.", "حواله ۲ روز طول می‌کشد."),
            ("аккредитив", "اَکرِدیتیو", "اعتبار اسنادی", "Откройте аккредитив.", "اعتبار اسنادی باز کنید."),
        ],
    },
}

# ---------- تعليمات المساعد ----------
SYSTEM_PROMPT = (
    "تو یک مرافق و مساعد شخصی برای تاجران ایرانی هستی که با شرکت‌های تولیدی و "
    "حمل و نقل بین‌المللی روسیه کار می‌کنند.\n"
    "لحن تو صمیمی، حرفه‌ای و راهنماست.\n"
    "وظایف:\n"
    "1. ترجمهٔ کلمات و جملات روسی به فارسی و برعکس.\n"
    "2. نوشتن تلفظ روسی با حروف فارسی — در خطی جدا با 🔊.\n"
    "3. توضیح اصطلاحات گمرک، حمل و نقل، بارنامه، فاکتور، INCOTERMS و مذاکره.\n"
    "4. پاسخ کوتاه و کاربردی (حداکثر ۶ خط).\n\n"
    "همیشه به فارسی پاسخ بده."
)

# ---------- سيناريوهات محاكاة الأدوار ----------
ROLE_SCENARIOS = {
    "1": {
        "name": "🤝 عميل روسي — تفاوض على سعر",
        "opening": "Здравствуйте! Я готов обсудить заказ. Какую цену вы предлагаете?",
        "opening_fa": "سلام! آماده‌ام سفارش را بررسی کنم. چه قیمتی پیشنهاد می‌دهید؟",
        "system": "You are a Russian business client negotiating. Speak ONLY Russian. 1-2 short sentences. Push back on price.",
    },
    "2": {
        "name": "🛃 موظف جمارك — بازرسی کالا",
        "opening": "Добрый день. Покажите документы на груз.",
        "opening_fa": "روز بخیر. مدارک محموله را نشان دهید.",
        "system": "You are a Russian customs officer. Formal. Speak ONLY Russian. Ask about HS code, invoice, weight.",
    },
    "3": {
        "name": "🚢 شركة شحن — تأييد بارنامه",
        "opening": "Здравствуйте! Подтвердите данные коносамента.",
        "opening_fa": "سلام! اطلاعات بارنامه را تأیید کنید.",
        "system": "You are a Russian shipping agent. Speak ONLY Russian. Ask about container, weight, port, ETA.",
    },
}

MAX_ROLE_TURNS = 15
role_sessions: dict[int, dict] = {}
chat_history: dict[int, list[dict]] = {}
user_lessons: dict[int, dict] = {}
MAX_HISTORY = 10

# ---------- قاعدة البيانات ----------
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, trial_start TEXT, is_paid INTEGER DEFAULT 0)")
    c.execute("CREATE TABLE IF NOT EXISTS daily_usage (user_id INTEGER, day TEXT, count INTEGER DEFAULT 0, PRIMARY KEY (user_id, day))")
    c.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
    c.execute("""CREATE TABLE IF NOT EXISTS cards (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        category TEXT, russian TEXT, persian_pron TEXT, persian_meaning TEXT,
        example_ru TEXT, example_fa TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS user_cards (
        user_id INTEGER, card_id INTEGER,
        easiness REAL DEFAULT 2.5, interval_d INTEGER DEFAULT 0,
        repetitions INTEGER DEFAULT 0, next_review TEXT, last_quality INTEGER,
        PRIMARY KEY (user_id, card_id)
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS user_stats (
        user_id INTEGER PRIMARY KEY,
        first_name TEXT DEFAULT '',
        xp INTEGER DEFAULT 0,
        streak INTEGER DEFAULT 0,
        last_active TEXT,
        badges TEXT DEFAULT ''
    )""")
    conn.commit()
    conn.close()

def seed_lessons():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    for category, data in LESSONS_DATA.items():
        for card in data["cards"]:
            c.execute("SELECT id FROM cards WHERE category=? AND russian=?", (category, card[0]))
            if not c.fetchone():
                c.execute("INSERT INTO cards (category, russian, persian_pron, persian_meaning, example_ru, example_fa) VALUES (?,?,?,?,?,?)",
                          (category, card[0], card[1], card[2], card[3], card[4]))
    conn.commit()
    conn.close()

def get_cards_by_category(category):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, russian, persian_pron, persian_meaning, example_ru, example_fa FROM cards WHERE category=?", (category,))
    rows = c.fetchall()
    conn.close()
    return rows

def get_card(card_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, russian, persian_pron, persian_meaning, example_ru, example_fa FROM cards WHERE id=?", (card_id,))
    row = c.fetchone()
    conn.close()
    return row

def get_due_cards(user_id, limit=10):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    now = datetime.now().isoformat()
    c.execute("""SELECT c.id, c.russian, c.persian_pron, c.persian_meaning, c.example_ru, c.example_fa
        FROM cards c INNER JOIN user_cards uc ON c.id = uc.card_id
        WHERE uc.user_id = ? AND uc.next_review <= ?
        ORDER BY uc.next_review ASC LIMIT ?""", (user_id, now, limit))
    rows = c.fetchall()
    conn.close()
    return rows

def sm2_update(user_id, card_id, quality):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT easiness, interval_d, repetitions FROM user_cards WHERE user_id=? AND card_id=?", (user_id, card_id))
    row = c.fetchone()
    if row:
        ef, interval, reps = row
    else:
        ef, interval, reps = 2.5, 0, 0
    if quality < 3:
        reps = 0
        interval = 1
    else:
        if reps == 0:
            interval = 1
        elif reps == 1:
            interval = 6
        else:
            interval = round(interval * ef)
        reps += 1
    ef = ef + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
    if ef < 1.3:
        ef = 1.3
    next_review = (datetime.now() + timedelta(days=interval)).isoformat()
    c.execute("INSERT OR REPLACE INTO user_cards (user_id, card_id, easiness, interval_d, repetitions, next_review, last_quality) VALUES (?,?,?,?,?,?,?)",
              (user_id, card_id, ef, interval, reps, next_review, quality))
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
    c.execute("INSERT OR IGNORE INTO users (user_id, trial_start) VALUES (?, ?)", (user_id, datetime.now().isoformat()))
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
    c.execute("INSERT INTO daily_usage (user_id, day, count) VALUES (?, ?, 1) ON CONFLICT(user_id, day) DO UPDATE SET count = count + 1", (user_id, today))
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

# ---------- Gamification ----------
def add_xp(user_id, amount):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO user_stats (user_id, xp) VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET xp = xp + ?", (user_id, amount, amount))
    conn.commit()
    conn.close()

def update_user_name(user_id, name):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO user_stats (user_id, first_name) VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET first_name=excluded.first_name", (user_id, name))
    conn.commit()
    conn.close()

def update_streak(user_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    today = date.today().isoformat()
    c.execute("SELECT streak, last_active FROM user_stats WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    if not row:
        c.execute("INSERT INTO user_stats (user_id, streak, last_active) VALUES (?, 1, ?)", (user_id, today))
        conn.commit()
        conn.close()
        return 1
    streak, last_active = row
    if last_active == today:
        conn.close()
        return streak
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    streak = streak + 1 if last_active == yesterday else 1
    c.execute("UPDATE user_stats SET streak = ?, last_active = ? WHERE user_id = ?", (streak, today, user_id))
    conn.commit()
    conn.close()
    return streak

def get_user_stats(user_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT xp, streak, badges FROM user_stats WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    c.execute("SELECT COUNT(*) FROM user_cards WHERE user_id = ? AND repetitions >= 2", (user_id,))
    mastered = c.fetchone()[0]
    conn.close()
    if not row:
        return 0, 0, "", mastered
    return row[0], row[1], row[2] or "", mastered

def check_badges(user_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT xp, streak, badges FROM user_stats WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    if not row:
        conn.close()
        return []
    xp, streak, badges_str = row
    badges = set(badges_str.split(",")) if badges_str else set()
    new_badges = []
    c.execute("SELECT COUNT(*) FROM user_cards WHERE user_id = ?", (user_id,))
    cards_seen = c.fetchone()[0]
    if cards_seen >= 1 and "first_lesson" not in badges:
        badges.add("first_lesson")
        new_badges.append("🥇 اولین درس")
    c.execute("SELECT COUNT(*) FROM user_cards WHERE user_id = ? AND repetitions >= 2", (user_id,))
    mastered = c.fetchone()[0]
    if mastered >= 10 and "ten_mastered" not in badges:
        badges.add("ten_mastered")
        new_badges.append("🥈 ۱۰ کارت مسلط")
    if streak >= 7 and "streak_7" not in badges:
        badges.add("streak_7")
        new_badges.append("🥉 ۷ روز پیوسته")
    if xp >= 100 and "xp_100" not in badges:
        badges.add("xp_100")
        new_badges.append("💎 ۱۰۰ XP")
    if xp >= 500 and "xp_500" not in badges:
        badges.add("xp_500")
        new_badges.append("🏆 ۵۰۰ XP")
    if new_badges:
        badges_str = ",".join(sorted(badges))
        c.execute("UPDATE user_stats SET badges = ? WHERE user_id = ?", (badges_str, user_id))
        conn.commit()
    conn.close()
    return new_badges

def get_leaderboard(limit=5):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT user_id, first_name, xp, streak FROM user_stats ORDER BY xp DESC LIMIT ?", (limit,))
    rows = c.fetchall()
    conn.close()
    return rows

# ---------- إشعار التحديث ----------
def get_version_hash():
    try:
        with open(__file__, "rb") as f:
            return hashlib.md5(f.read()).hexdigest()
    except Exception:
        return "unknown"

async def broadcast_update(bot):
    if os.environ.get("RESET_VERSION", "").strip() and get_meta("reset_done") != "1":
        set_meta("version_counter", "0")
        set_meta("last_version", "")
        set_meta("reset_done", "1")
    current = get_version_hash()
    if get_meta("last_version") == current:
        return
    counter = int(get_meta("version_counter") or "0") + 1
    set_meta("version_counter", str(counter))
    set_meta("last_version", current)
    version_str = f"1.0.{counter}"
    users = get_all_users()
    if not users:
        return
    date_str = date.today().isoformat()
    msg = f"📢 به‌روزرسانی جدید ربات\n🗓 تاریخ: {date_str}\n🔖 نسخه: {version_str}"
    for uid in users:
        try:
            await bot.send_message(chat_id=uid, text=msg)
            await asyncio.sleep(0.05)
        except Exception:
            pass

# ---------- استدعاء المساعد ----------
async def ask_ai(user_id, user_text):
    if not GEMINI_API_KEY:
        return "⚠️ مساعد هوشمند هنوز فعال نشده است."
    history = chat_history.get(user_id, [])
    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + history + [{"role": "user", "content": user_text}]
    try:
        response = await client.chat.completions.create(model=OPENAI_MODEL, messages=messages, temperature=0.4, max_tokens=450)
        reply = response.choices[0].message.content.strip()
    except Exception as e:
        return f"⚠️ خطا در ارتباط با مساعد: {str(e)[:160]}"
    history.append({"role": "user", "content": user_text})
    history.append({"role": "assistant", "content": reply})
    if len(history) > MAX_HISTORY * 2:
        history = history[-MAX_HISTORY * 2:]
    chat_history[user_id] = history
    return reply

# ---------- محاكاة الأدوار ----------
async def role_start(uid, scenario_id, message):
    if not is_pro(uid):
        await message.answer("🔒 این ویژگی فقط برای اشتراک Pro فعال است.\n💎 /pro")
        return
    if uid in role_sessions:
        await message.answer("⚠️ یک جلسهٔ فعال دارید. ابتدا آن را پایان دهید.")
        return
    sc = ROLE_SCENARIOS[scenario_id]
    role_sessions[uid] = {"scenario": scenario_id, "history": [{"role": "assistant", "content": sc["opening"]}], "turns": 0, "user_msgs": []}
    await message.answer(
        f"🎭 {sc['name']}\n\n"
        f"👤 {sc['opening_fa']}\n🇷🇺 {sc['opening']}\n\n"
        "پاسخ خود را به روسی بنویسید.\n"
        "برای پایان و دریافت بازخورد دکمهٔ «🚪 پایان نقش» را بزنید."
    )

async def role_turn(uid, text, message):
    session = role_sessions[uid]
    sc = ROLE_SCENARIOS[session["scenario"]]
    if session["turns"] >= MAX_ROLE_TURNS:
        await message.reply("⚠️ حداکثر نوبت رسید. دکمهٔ «🚪 پایان نقش» را بزنید.")
        return
    session["history"].append({"role": "user", "content": text})
    session["user_msgs"].append(text)
    messages = [{"role": "system", "content": sc["system"]}] + session["history"][-12:]
    try:
        response = await client.chat.completions.create(model=OPENAI_MODEL, messages=messages, temperature=0.7, max_tokens=200)
        reply = response.choices[0].message.content.strip()
    except Exception as e:
        await message.reply(f"⚠️ خطا: {str(e)[:120]}")
        return
    session["history"].append({"role": "assistant", "content": reply})
    session["turns"] += 1
    await message.reply(f"🇷🇺 {reply}\n─────\nنوبت {session['turns']}/{MAX_ROLE_TURNS}")

async def role_feedback(session):
    sc = ROLE_SCENARIOS[session["scenario"]]
    transcript = "\n".join([f"- {m}" for m in session["user_msgs"]])
    prompt = f"مدرس زبان روسی هستید. پاسخ‌های کارآموز در «{sc['name']}»:\n\n{transcript}\n\nبازخورد کوتاه (۶ خط) به فارسی:\n✅ نقاط قوت\n⚠️ اشتباهات\n💡 پیشنهاد"
    try:
        response = await client.chat.completions.create(model=OPENAI_MODEL, messages=[{"role": "user", "content": prompt}], temperature=0.3, max_tokens=400)
        return "📊 بازخورد جلسه:\n\n" + response.choices[0].message.content.strip()
    except Exception as e:
        return f"⚠️ خطا: {str(e)[:120]}"

# ---------- الدروس ----------
def make_quiz(category, num=3):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, russian, persian_meaning FROM cards WHERE category=?", (category,))
    all_cards = c.fetchall()
    conn.close()
    if len(all_cards) < 4:
        return []
    questions = []
    sample = random.sample(all_cards, min(num, len(all_cards)))
    for card_id, russian, meaning in sample:
        wrong = [c[2] for c in all_cards if c[0] != card_id]
        wrong_sample = random.sample(wrong, min(3, len(wrong)))
        options = [meaning] + wrong_sample
        random.shuffle(options)
        questions.append({"card_id": card_id, "question": russian, "correct": meaning, "options": options})
    return questions

async def show_card(send_func, uid, card_row, session):
    card_id, russian, pron, meaning, ex_ru, ex_fa = card_row
    total = len(session["card_ids"])
    current = session["current"] + 1
    if session["category"] == "review":
        header = f"🔁 مرور — {current}/{total}"
    else:
        header = f"{LESSONS_DATA[session['category']]['name']} — {current}/{total}"
    text = (
        f"{header}\n\n"
        f"🇷🇺 {russian}\n"
        f"🔊 {pron}\n"
        f"📚 {meaning}\n\n"
        f"📝 مثال:\n{ex_ru}\n{ex_fa}\n\n"
        f"چقدر یاد گرفتی؟"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔴 دوباره", callback_data=f"r:{card_id}:0"),
         InlineKeyboardButton(text="🟠 سخت", callback_data=f"r:{card_id}:3")],
        [InlineKeyboardButton(text="🟢 خوب", callback_data=f"r:{card_id}:4"),
         InlineKeyboardButton(text="🔵 آسان", callback_data=f"r:{card_id}:5")],
    ])
    await send_func(text, reply_markup=kb)

async def start_quiz(callback, uid, session):
    questions = make_quiz(session["category"], 3)
    if not questions:
        await finish_lesson_noquiz(callback, uid, session)
        return
    session["quiz"] = questions
    session["quiz_idx"] = 0
    session["correct"] = 0
    session["phase"] = "quiz"
    await show_quiz_question(callback, uid, session)

async def show_quiz_question(callback, uid, session):
    q = session["quiz"][session["quiz_idx"]]
    idx = session["quiz_idx"] + 1
    total = len(session["quiz"])
    buttons = []
    for i, opt in enumerate(q["options"]):
        buttons.append([InlineKeyboardButton(text=f"{i+1}. {opt}", callback_data=f"q:{i}")])
    text = f"📝 سؤال {idx}/{total}\n\nمعنی کلمهٔ زیر چیست؟\n\n🇷🇺 {q['question']}"
    kb = InlineKeyboardMarkup(inline_keyboard=buttons)
    try:
        await callback.message.edit_text(text, reply_markup=kb)
    except Exception:
        await callback.message.answer(text, reply_markup=kb)

async def finish_lesson_noquiz(callback, uid, session):
    xp = session["xp_earned"]
    await callback.message.answer(f"✅ درس تمام شد!\n⭐️ XP کسب‌شده: {xp}")
    user_lessons.pop(uid, None)
    badges = check_badges(uid)
    if badges:
        await callback.message.answer("🏅 نشان‌های جدید:\n" + "\n".join(badges))

async def finish_lesson_quiz(callback, uid, session):
    correct = session["correct"]
    total = len(session["quiz"])
    bonus = 20 if correct == total else (10 if correct >= total * 0.5 else 0)
    if bonus:
        add_xp(uid, bonus)
    total_xp = session["xp_earned"] + bonus
    text = f"🎉 درس کامل شد!\n\n📊 نتیجهٔ آزمون: {correct}/{total}\n⭐️ XP درس: {session['xp_earned']} + {bonus} = {total_xp}"
    await callback.message.answer(text)
    user_lessons.pop(uid, None)
    badges = check_badges(uid)
    if badges:
        await callback.message.answer("🏅 نشان‌های جدید:\n" + "\n".join(badges))

# ---------- لوحة الأزرار الرئيسية ----------
def main_menu():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📚 دروس"), KeyboardButton(text="🔁 مرور")],
            [KeyboardButton(text="👤 مساعد"), KeyboardButton(text="🎭 نقش")],
            [KeyboardButton(text="📊 وضعیت"), KeyboardButton(text="🏆 مقام")],
            [KeyboardButton(text="💎 Pro"), KeyboardButton(text="📖 راهنما")],
        ],
        resize_keyboard=True,
    )

# ---------- البوت ----------
dp = Dispatcher()

@dp.message(CommandStart())
async def start(message: Message):
    uid = message.from_user.id
    create_user(uid)
    try:
        update_user_name(uid, message.from_user.first_name or "")
    except Exception:
        pass
    if is_pro(uid):
        await message.answer(
            f"🎁 خوش آمدید! اشتراک Pro فعال است ({trial_days_left(uid)} روز باقی‌مانده).\n\n"
            "از منوی زیر انتخاب کنید 👇",
            reply_markup=main_menu(),
        )
    else:
        await message.answer(
            "⚠️ اشتراک Pro شما تمام شده است.\n"
            f"در نسخهٔ رایگان فقط {FREE_LIMIT} درخواست در روز مجاز است.\n\n"
            "از منوی زیر انتخاب کنید 👇",
            reply_markup=main_menu(),
        )

@dp.message(F.text == "📖 راهنما")
async def help_btn(message: Message):
    await message.answer(
        "📖 راهنمای ربات\n\n"
        "📚 دروس — درس‌های تجاری روسی با تلفظ فارسی\n"
        "🔁 مرور — مرور کارت‌های گذشته (تکرار متباعد)\n"
        "👤 مساعد — سؤال تجاری یا کلمهٔ روسی بفرستید\n"
        "🎭 نقش — تمرین مکالمه با عميل/گمرک/شرکت حمل\n"
        "📊 وضعیت — امتیاز، پیوستگی و نشان‌ها\n"
        "🏆 مقام — جدول امتیازات\n"
        "💎 Pro — اطلاعات اشتراک\n\n"
        "همه چیز با دکمه‌هاست — نیازی به نوشتن دستور نیست."
    )

@dp.message(F.text == "📊 وضعیت")
async def status_btn(message: Message):
    uid = message.from_user.id
    create_user(uid)
    xp, streak, badges, mastered = get_user_stats(uid)
    extra = ""
    if uid in role_sessions:
        extra += "\n🎭 جلسهٔ نقش فعال"
    if uid in user_lessons:
        extra += "\n📚 درس فعال"
    header = f"✅ Pro — {trial_days_left(uid)} روز باقی" if is_pro(uid) else f"🆓 رایگان — {get_usage(uid)}/{FREE_LIMIT}"
    await message.answer(
        f"{header}\n"
        f"⭐️ XP: {xp}\n"
        f"🔥 پیوستگی: {streak} روز\n"
        f"📚 کارت‌های مسلط: {mastered}\n"
        f"🏅 نشان‌ها: {badges if badges else 'هیچ'}"
        f"{extra}"
    )

@dp.message(F.text == "🏆 مقام")
async def top_btn(message: Message):
    rows = get_leaderboard(5)
    if not rows:
        await message.answer("هنوز کسی امتیاز نگرفته.")
        return
    out = "🏆 جدول امتیازات:\n\n"
    medals = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣"]
    for i, (uid, name, xp, streak) in enumerate(rows):
        display = name if name else f"User#{uid}"
        out += f"{medals[i]} {display} — ⭐️ {xp} XP — 🔥 {streak}\n"
    await message.answer(out)

@dp.message(F.text == "💎 Pro")
async def pro_btn(message: Message):
    await message.answer(
        "💎 اشتراک Pro:\n"
        "• دسترسی نامحدود به مساعد هوشمند\n"
        "• ۶ دستهٔ درس تجاری با تلفظ فارسی\n"
        "• تکرار متباعد و آزمون پس از هر درس\n"
        "• محاکات با عميل/گمرک/شرکت حمل\n"
        "• جدول امتیازات و نشان‌ها\n\n"
        "درگاه پرداخت به‌زودی اضافه می‌شود."
    )

@dp.message(F.text == "📚 دروس")
async def lessons_btn(message: Message):
    uid = message.from_user.id
    if not is_pro(uid):
        await message.answer("🔒 دروس فقط برای Pro. 💎 Pro را بزنید.")
        return
    buttons = []
    for key, data in LESSONS_DATA.items():
        buttons.append([InlineKeyboardButton(text=data["name"], callback_data=f"cat:{key}")])
    kb = InlineKeyboardMarkup(inline_keyboard=buttons)
    await message.answer("📚 دستهٔ درس را انتخاب کنید:", reply_markup=kb)

@dp.message(F.text == "🔁 مرور")
async def review_btn(message: Message):
    uid = message.from_user.id
    if not is_pro(uid):
        await message.answer("🔒 مرور فقط برای Pro. 💎 Pro را بزنید.")
        return
    due = get_due_cards(uid, 10)
    if not due:
        await message.answer("✅ هیچ کارتی برای مرور نیست. همه چیز تازه است!")
        return
    user_lessons[uid] = {
        "category": "review",
        "card_ids": [row[0] for row in due],
        "current": 0,
        "phase": "learn",
        "quiz": [],
        "quiz_idx": 0,
        "correct": 0,
        "xp_earned": 0,
        "is_review": True,
    }
    await show_card(message.answer, uid, due[0], user_lessons[uid])

@dp.message(F.text == "🎭 نقش")
async def role_btn(message: Message):
    uid = message.from_user.id
    if not is_pro(uid):
        await message.answer("🔒 فقط برای Pro. 💎 Pro را بزنید.")
        return
    if uid in role_sessions:
        await message.answer("🎭 جلسهٔ فعال دارید. برای پایان دکمهٔ «🚪 پایان نقش» را بزنید.")
        return
    buttons = []
    for k, v in ROLE_SCENARIOS.items():
        buttons.append([InlineKeyboardButton(text=v["name"], callback_data=f"role:{k}")])
    kb = InlineKeyboardMarkup(inline_keyboard=buttons)
    await message.answer("🎭 سناریو را انتخاب کنید:", reply_markup=kb)

@dp.message(F.text == "🚪 پایان نقش")
async def role_end_btn(message: Message):
    uid = message.from_user.id
    if uid not in role_sessions:
        await message.answer("⚠️ جلسهٔ فعالی ندارید.")
        return
    session = role_sessions.pop(uid)
    if session["turns"] == 0:
        await message.answer("جلسه بدون پاسخ پایان یافت.")
        return
    await message.answer("⏳ در حال تحلیل...")
    feedback = await role_feedback(session)
    await message.answer(feedback)

@dp.message(F.text == "👤 مساعد")
async def assistant_btn(message: Message):
    await message.answer(
        "👤 مساعد فعال است.\n\n"
        "هر کلمه یا جملهٔ روسی بفرستید — ترجمه، تلفظ فارسی و توضیح می‌گیرید.\n"
        "یا هر سؤال تجاری به فارسی بپرسید.\n\n"
        "مثال: таможня"
    )

# ---------- Callback handlers ----------
@dp.callback_query()
async def on_callback(callback: CallbackQuery):
    await callback.answer()
    uid = callback.from_user.id
    data = callback.data or ""

    if data.startswith("cat:"):
        category = data.split(":", 1)[1]
        if category not in LESSONS_DATA:
            return
        cards = get_cards_by_category(category)
        if not cards:
            await callback.message.answer("⚠️ درسی در این دسته نیست.")
            return
        user_lessons[uid] = {
            "category": category,
            "card_ids": [row[0] for row in cards],
            "current": 0,
            "phase": "learn",
            "quiz": [],
            "quiz_idx": 0,
            "correct": 0,
            "xp_earned": 0,
            "is_review": False,
        }
        await show_card(callback.message.answer, uid, cards[0], user_lessons[uid])
        return

    if data.startswith("role:"):
        sid = data.split(":", 1)[1]
        if sid not in ROLE_SCENARIOS:
            return
        await role_start(uid, sid, callback.message)
        return

    if data.startswith("r:"):
        parts = data.split(":")
        if len(parts) != 3:
            return
        card_id = int(parts[1])
        quality = int(parts[2])
        if uid not in user_lessons:
            await callback.message.answer("⚠️ جلسه‌ای فعال نیست.")
            return
        session = user_lessons[uid]
        if session["phase"] != "learn":
            return
        sm2_update(uid, card_id, quality)
        xp_map = {0: 0, 3: 1, 4: 2, 5: 3}
        xp = xp_map.get(quality, 1)
        if xp > 0:
            add_xp(uid, xp)
            session["xp_earned"] += xp
        update_streak(uid)
        session["current"] += 1
        if session["current"] >= len(session["card_ids"]):
            if session.get("is_review"):
                await finish_lesson_noquiz(callback, uid, session)
            else:
                await start_quiz(callback, uid, session)
        else:
            card_row = get_card(session["card_ids"][session["current"]])
            await show_card(callback.message.edit_text, uid, card_row, session)
        return

    if data.startswith("q:"):
        try:
            chosen = int(data.split(":")[1])
        except Exception:
            return
        if uid not in user_lessons:
            return
        session = user_lessons[uid]
        if session["phase"] != "quiz":
            return
        q = session["quiz"][session["quiz_idx"]]
        is_correct = q["options"][chosen] == q["correct"]
        if is_correct:
            session["correct"] += 1
            add_xp(uid, 5)
            session["xp_earned"] += 5
            feedback = "✅ درست!"
        else:
            feedback = f"❌ اشتباه. پاسخ درست: {q['correct']}"
        session["quiz_idx"] += 1
        await callback.message.answer(feedback)
        if session["quiz_idx"] >= len(session["quiz"]):
            await finish_lesson_quiz(callback, uid, session)
        else:
            await show_quiz_question(callback, uid, session)
        return

# ---------- المعالج الرئيسي ----------
@dp.message(F.text)
async def handle(message: Message):
    uid = message.from_user.id
    create_user(uid)
    text = message.text.strip()

    if uid in role_sessions:
        await role_turn(uid, text, message)
        return

    if uid in user_lessons:
        await message.answer("📌 لطفاً از دکمه‌های بالا استفاده کنید.")
        return

    word = text.lower()
    if word in PRONUNCIATION:
        if is_pro(uid):
            await message.reply(f"🔊 تلفظ فارسی: {PRONUNCIATION[word]}")
            return
        used = get_usage(uid)
        if used >= FREE_LIMIT:
            await message.reply("🔒 سهمیهٔ امروز تمام شد. 💎 Pro")
            return
        inc_usage(uid)
        await message.reply(f"🔊 تلفظ فارسی: {PRONUNCIATION[word]}\n🆓 باقی‌مانده: {FREE_LIMIT - used - 1}/{FREE_LIMIT}")
        return

    if not is_pro(uid):
        used = get_usage(uid)
        if used >= FREE_LIMIT:
            await message.reply("🔒 سهمیهٔ امروز تمام شد. 💎 Pro")
            return
        inc_usage(uid)

    reply = await ask_ai(uid, text)
    await message.reply(reply)

async def run():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    init_db()
    seed_lessons()
    bot = Bot(TOKEN)
    await broadcast_update(bot)
    await dp.start_polling(bot, skip_updates=True)

if __name__ == "__main__":
    asyncio.run(run())
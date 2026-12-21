# main.py
import os
import re
import json
import asyncio
import sqlite3
import hashlib
import random
import tempfile
from datetime import datetime, timedelta, date
from baleropy import Bot, Dispatcher, F
from baleropy.filters import CommandStart
from baleropy.types import (
    Message, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton
)
from openai import AsyncOpenAI
from fsrs import Scheduler, Card as FSRSCard, Rating

# ====================== الإعدادات ======================
TOKEN = os.environ["BALE_TOKEN"]
DB_PATH = os.environ.get("DATABASE_PATH", "/data/bot.db")
TRIAL_DAYS = int(os.environ.get("TRIAL_DAYS", "3"))
FREE_LIMIT = int(os.environ.get("FREE_LIMIT", "3"))

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gemini-3.5-flash")
OPENAI_BASE_URL = os.environ.get(
    "OPENAI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/"
).strip()
TTS_ENABLED = os.environ.get("TTS_ENABLED", "true").lower() == "true"
ASR_ENABLED = os.environ.get("ASR_ENABLED", "true").lower() == "true"

# ====================== بيانات الدفع ======================
BANK_CARD = "5894631208560128"
BANK_NAME = "بانک رفاه به نام کریمی"
PRICE_MAIN = "۱,۰۰۰,۰۰۰ تومان"
PRICE_DISCOUNTED = "۵۰۰,۰۰۰ تومان"
DISCOUNT_PERCENT = "۵۰٪"

# ====================== متن خوش‌آمدگویی ======================
WELCOME_TEXT = (
    "🎉 به ربات زبان انگلیسی تجاری خوش آمدید! 🇬🇧\n\n"
    "🤖 همراه و دستیار شخصی شما برای یادگیری انگلیسی در حوزهٔ تجارت، تولید، گمرک، حمل و نقل و مذاکره.\n\n"
    "✨ در انتظار شما:\n"
    "📚 هشت دستهٔ درس تجاری\n"
    "🔊 تلفظ فارسی و صوتی\n"
    "🎭 تمرین مکالمه با مشتری، گمرک و شرکت حمل\n"
    "📝 آزمون تعیین سطح و تمرین تلفظ\n"
    "🏆 امتیاز، نشان و جدول قهرمانان\n\n"
    "🎁 سه روز Pro رایگان و خودکار!\n\n"
    "🌐 https://ble.ir/ZabaneRussiBot"
)

bot = Bot(TOKEN)

# ====================== LLM متعدد المزوّدين ======================
LLM_PROVIDERS = []

def build_llm_providers():
    global LLM_PROVIDERS
    LLM_PROVIDERS = []
    if GEMINI_API_KEY:
        LLM_PROVIDERS.append({
            "name": "gemini",
            "client": AsyncOpenAI(api_key=GEMINI_API_KEY, base_url=OPENAI_BASE_URL or None),
            "model": OPENAI_MODEL,
        })
    if GROQ_API_KEY:
        LLM_PROVIDERS.append({
            "name": "groq",
            "client": AsyncOpenAI(api_key=GROQ_API_KEY, base_url="https://api.groq.com/openai/v1"),
            "model": "llama-3.3-70b-versatile",
        })
    if OPENROUTER_API_KEY:
        LLM_PROVIDERS.append({
            "name": "openrouter",
            "client": AsyncOpenAI(api_key=OPENROUTER_API_KEY, base_url="https://openrouter.ai/api/v1"),
            "model": os.environ.get("OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free"),
        })
    if DEEPSEEK_API_KEY:
        LLM_PROVIDERS.append({
            "name": "deepseek",
            "client": AsyncOpenAI(api_key=DEEPSEEK_API_KEY, base_url="https://api.deepseek.com/v1"),
            "model": "deepseek-chat",
        })

build_llm_providers()

groq_client = (
    AsyncOpenAI(api_key=GROQ_API_KEY, base_url="https://api.groq.com/openai/v1")
    if GROQ_API_KEY else None
)

# ====================== القاموس السريع (إنجليزي → تلفظ فارسي) ======================
PRONUNCIATION = {
    "customs": "کاستامز (گمرک)",
    "declaration": "دِکلارِیشِن (اظهارنامه)",
    "duty": "دیوتی (عوارض گمرکی)",
    "container": "کانتینِر (کانتینر)",
    "freight": "فْرِیت (کرایه حمل)",
    "discount": "دیسکانت (تخفیف)",
    "delivery": "دِلیوِری (تحویل)",
    "cargo": "کارگو (محموله)",
    "shipment": "شیپمِنت (ارسال کالا)",
    "invoice": "اینوُیس (فاکتور)",
}

# ====================== الدروس ======================
LESSONS_DATA = {
    "factory": {
        "name": "🏭 کارخانه و تولید",
        "cards": [
            ("factory", "فَکتوری", "کارخانه", "Our factory produces equipment.", "کارخانهٔ ما تجهیزات تولید می‌کند."),
            ("production", "پْروداکشِن", "تولید", "Production grows every year.", "تولید هر سال رشد می‌کند."),
            ("order", "اُردِر", "سفارش", "We received a large order.", "سفارش بزرگی دریافت کردیم."),
            ("quality", "کوالیتی", "کیفیت", "Product quality is high.", "کیفیت محصولات بالاست."),
            ("delivery time", "دِلیوِری تایم", "مهلت تحویل", "Delivery time is two weeks.", "مهلت تحویل دو هفته است."),
            ("sample", "سَمپِل", "نمونه", "Please send a sample.", "لطفاً نمونه را بفرستید."),
            ("batch", "بَتچ", "دسته/محموله", "The batch is ready.", "محموله آماده است."),
            ("capacity", "کَپَسِتی", "ظرفیت تولید", "Factory capacity is 1000 tons.", "ظرفیت کارخانه ۱۰۰۰ تن است."),
            ("raw materials", "را مَتیریالز", "مواد اولیه", "Raw materials come from Iran.", "مواد اولیه از ایران تأمین می‌شود."),
            ("packaging", "پَکِجینگ", "بسته‌بندی", "Packaging must be strong.", "بسته‌بندی باید محکم باشد."),
        ],
    },
    "client": {
        "name": "👤 مشتری و مذاکره",
        "cards": [
            ("client", "کلایِنت", "مشتری", "The client wants a discount.", "مشتری تخفیف می‌خواهد."),
            ("price", "پرایس", "قیمت", "The price is too high.", "قیمت خیلی بالاست."),
            ("discount", "دیسکانت", "تخفیف", "We offer 10% discount.", "ما ۱۰ درصد تخفیف می‌دهیم."),
            ("contract", "کانترَکت", "قرارداد", "Let's sign the contract today.", "قرارداد را امروز امضا کنیم."),
            ("terms", "تِرمس", "شرایط", "Payment terms — down payment.", "شرایط پرداخت پیش‌پرداخت است."),
            ("payment", "پِیمِنت", "پرداخت", "Payment went through.", "پرداخت با موفقیت انجام شد."),
            ("down payment", "داون پِیمِنت", "پیش‌پرداخت", "30% down payment required.", "پیش‌پرداخت ۳۰ درصد لازم است."),
            ("negotiation", "نِگوشی‌اِیشِن", "مذاکره", "Negotiations went well.", "مذاکرات با موفقیت انجام شد."),
            ("supplier", "سَپلایِر", "تأمین‌کننده", "The supplier delayed shipment.", "تأمین‌کننده ارسال را به تأخیر انداخت."),
            ("buyer", "بایِر", "خریدار", "The buyer cancelled the batch.", "خریدار از محموله صرف‌نظر کرد."),
        ],
    },
    "shop": {
        "name": "🏪 فروشگاه و خرده‌فروشی",
        "cards": [
            ("shop", "شاپ", "فروشگاه", "The shop opens at 9.", "فروشگاه ساعت ۹ باز می‌شود."),
            ("goods", "گودز", "کالا", "These goods are popular.", "این کالا پرطرفدار است."),
            ("showcase", "شوکِیس", "ویترین", "Put the goods in the showcase.", "کالا را در ویترین بگذارید."),
            ("warehouse", "وِرهاوس", "انبار", "Little stock left in warehouse.", "در انبار کالای کمی مانده."),
            ("retail", "ریتِیل", "خرده‌فروشی", "We sell retail.", "ما خرده‌فروشی می‌کنیم."),
            ("wholesale", "هول‌سِیل", "عمده‌فروشی", "Wholesale prices are lower.", "قیمت‌های عمده پایین‌تر است."),
            ("product range", "پروداکت رِینج", "تنوع کالا", "The product range is wide.", "تنوع کالای فروشگاه زیاد است."),
            ("stock", "استاک", "موجودی", "Stock — 50 pieces.", "موجودی انبار ۵۰ عدد است."),
            ("expiry date", "اِکسپایری دِیت", "تاریخ انقضا", "Expiry date is 6 months.", "تاریخ انقضا ۶ ماه است."),
            ("cashier", "کَشیر", "صندوق فروش", "Cashier works till 10 pm.", "صندوق تا ۱۰ شب کار می‌کند."),
        ],
    },
    "customs": {
        "name": "🛃 گمرک",
        "cards": [
            ("customs", "کاستامز", "گمرک", "The cargo is held at customs.", "محموله در گمرک متوقف شده."),
            ("declaration", "دِکلارِیشِن", "اظهارنامه", "Fill the customs declaration.", "اظهارنامهٔ گمرکی را پر کنید."),
            ("duty", "دیوتی", "عوارض گمرکی", "Duty is 15%.", "عوارض گمرکی ۱۵ درصد است."),
            ("HS code", "اِچ اِس کُد", "کد HS", "Enter the HS code.", "کد HS را وارد کنید."),
            ("inspection", "اینسپِکشِن", "بازرسی", "Customs inspection scheduled.", "بازرسی گمرکی تعیین شده."),
            ("certificate", "سِرتیفیکِیت", "گواهی", "Conformity certificate needed.", "گواهی انطباق لازم است."),
            ("customs clearance", "کاستامز کلیرِنس", "ترخیص کالا", "Clearance took 3 days.", "ترخیص کالا ۳ روز طول کشید."),
            ("customs broker", "کاستامز بروکِر", "کارگزار گمرکی", "Hire a customs broker.", "کارگزار گمرکی استخدام کنید."),
            ("cargo value", "کارگو وَلو", "ارزش محموله", "Enter the cargo value.", "ارزش محموله را وارد کنید."),
            ("origin", "اُریجین", "مبدأ", "Country of origin — Iran.", "کشور مبدأ ایران است."),
            ("gross weight", "گروس وِیت", "وزن ناخالص", "Gross weight — 2000 kg.", "وزن ناخالص ۲۰۰۰ کیلوگرم است."),
            ("net weight", "نِت وِیت", "وزن خالص", "Net weight — 1800 kg.", "وزن خالص ۱۸۰۰ کیلوگرم است."),
            ("transit", "ترانزیت", "ترانزیت", "Cargo transits through Turkey.", "محموله از ترکیه ترانزیت می‌شود."),
            ("fine", "فاین", "جریمه", "Customs imposed a fine.", "گمرک جریمه کرد."),
            ("detention", "دی‌تِنشِن", "توقیف", "Cargo detention — 5 days.", "توقیف محموله ۵ روز است."),
        ],
    },
    "shipping": {
        "name": "🚢 حمل و نقل بین‌المللی",
        "cards": [
            ("delivery", "دِلیوِری", "تحویل", "Delivery takes 10 days.", "تحویل ۱۰ روز طول می‌کشد."),
            ("container", "کانتینِر", "کانتینر", "Container is at the port.", "کانتینر در بندر است."),
            ("bill of lading", "بیل آو لِیدینگ", "بارنامهٔ دریایی", "Confirm the bill of lading.", "بارنامه را تأیید کنید."),
            ("freight", "فْرِیت", "کرایهٔ حمل", "Freight cost went up.", "هزینهٔ کرایه بالا رفته."),
            ("port", "پُرت", "بندر", "Novorossiysk port is closed.", "بندر نووروسیسک بسته است."),
            ("delivery time", "دِلیوِری تایم", "زمان تحویل", "Delivery time — one month.", "زمان تحویل یک ماه است."),
            ("shipment", "شیپمِنت", "ارسال کالا", "Shipment scheduled for Friday.", "ارسال برای جمعه تعیین شده."),
            ("carrier", "کَریِر", "حمل‌کننده", "Carrier confirmed the booking.", "حمل‌کننده رزرو را تأیید کرد."),
            ("route", "روت", "مسیر", "Route goes through Caspian.", "مسیر از خزر می‌گذرد."),
            ("customs warehouse", "کاستامز وِرهاوس", "انبار گمرکی", "Cargo at customs warehouse.", "محموله در انبار گمرکی است."),
            ("waybill", "وِی‌بیل", "بارنامهٔ حمل", "Issue the waybill.", "بارنامهٔ حمل را صادر کنید."),
            ("cargo insurance", "کارگو اینشورِنس", "بیمهٔ محموله", "Cargo insurance is mandatory.", "بیمهٔ محموله الزامی است."),
            ("consolidated cargo", "کانسالیدِیتِد کارگو", "محمولهٔ تجمیعی", "Consolidated cargo is cheaper.", "محمولهٔ تجمیعی ارزان‌تر است."),
            ("seal", "سیل", "پلمب", "Container seal is intact.", "پلمب کانتینر سالم است."),
            ("arrival", "اَرایوَل", "ورود", "Vessel arrival — tomorrow.", "ورود کشتی فردا است."),
        ],
    },
    "payment": {
        "name": "💳 پرداخت و امور مالی",
        "cards": [
            ("payment", "پِیمِنت", "پرداخت", "Payment by invoice.", "پرداخت طبق فاکتور."),
            ("invoice", "اینوُیس", "فاکتور", "Issue a $10,000 invoice.", "فاکتور ۱۰ هزار دلاری صادر کنید."),
            ("currency", "کِرِنسی", "ارز", "Which currency?", "پرداخت به چه ارزی است؟"),
            ("bank", "بَنک", "بانک", "The bank confirmed transfer.", "بانک حواله را تأیید کرد."),
            ("transfer", "ترانسفِر", "حواله", "Transfer takes 2 days.", "حواله ۲ روز طول می‌کشد."),
            ("letter of credit", "لِتِر آو کرِدیت", "اعتبار اسنادی", "Open a letter of credit.", "اعتبار اسنادی باز کنید."),
            ("down payment", "داون پِیمِنت", "پیش‌پرداخت", "Down payment 30%.", "پیش‌پرداخت ۳۰ درصد است."),
            ("debt", "دِت", "بدهی", "Debt was settled.", "بدهی تسویه شد."),
            ("installment", "اینستالمِنت", "پرداخت (قسط)", "Installment paid.", "پرداخت انجام شد."),
            ("bank fee", "بَنک فی", "کارمزد بانک", "Bank fee 1%.", "کارمزد بانک ۱ درصد است."),
            ("payment term", "پِیمِنت تِرم", "مهلت پرداخت", "Payment term 30 days.", "مهلت پرداخت ۳۰ روز است."),
            ("foreign currency account", "فارِن کِرِنسی اَکاونـت", "حساب ارزی", "Open a foreign currency account.", "حساب ارزی باز کنید."),
        ],
    },
    "incoterms": {
        "name": "📜 اینکوترمز",
        "cards": [
            ("EXW", "اِکس وُرکس", "تحویل در محل کارخانه", "EXW — buyer picks up goods at the factory.", "EXW — خریدار کالا را از کارخانه تحویل می‌گیرد."),
            ("FCA", "اِف سی اِی", "تحویل به حمل‌کننده", "FCA — seller delivers goods to carrier.", "FCA — فروشنده کالا را به حمل‌کننده تحویل می‌دهد."),
            ("FAS", "اِف اِی اِس", "تحویل در کنار کشتی", "FAS — goods alongside the ship.", "FAS — کالا در کنار کشتی."),
            ("FOB", "اِف اُو بی", "تحویل روی کشتی", "FOB — goods on board the ship.", "FOB — کالا روی عرشهٔ کشتی."),
            ("CFR", "سی اِف آر", "هزینه و کرایه حمل", "CFR — seller pays freight.", "CFR — فروشنده کرایه حمل را می‌پردازد."),
            ("CIF", "سی آی اِف", "هزینه، بیمه و کرایه", "CIF — seller insures the cargo.", "CIF — فروشنده محموله را بیمه می‌کند."),
            ("CPT", "سی پی تی", "کرایه پرداخت‌شده تا", "CPT — freight paid to destination.", "CPT — کرایه تا مقصد پرداخت شده."),
            ("CIP", "سی آی پی", "کرایه و بیمه پرداخت‌شده تا", "CIP — freight and insurance paid.", "CIP — کرایه و بیمه تا مقصد پرداخت شده."),
            ("DAP", "دی اِی پی", "تحویل در محل مقصد", "DAP — delivery at agreed place.", "DAP — تحویل در محل توافق‌شده."),
            ("DPU", "دی پی یو", "تحویل در محل تخلیه", "DPU — delivery after unloading.", "DPU — تحویل پس از تخلیه."),
            ("DDP", "دی دی پی", "تحویل با پرداخت عوارض", "DDP — seller pays duty.", "DDP — فروشنده عوارض را می‌پردازد."),
        ],
    },
    "grammar": {
        "name": "📐 دستور زبان تجاری",
        "cards": [
            ("I would like to order", "آی وود لایک تو اُردِر", "من می‌خواهم سفارش دهم", "I would like to order 500 pieces.", "من می‌خواهم ۵۰۰ عدد سفارش دهم."),
            ("We offer", "وی آفِر", "ما پیشنهاد می‌دهیم", "We offer a price of $10.", "ما قیمت ۱۰ دلار پیشنهاد می‌دهیم."),
            ("Can you", "کَن یو", "آیا می‌توانید", "Can you lower the price?", "آیا می‌توانید قیمت را کم کنید؟"),
            ("We need", "وی نید", "ما نیاز داریم", "We need 1000 units.", "ما به ۱۰۰۰ واحد نیاز داریم."),
            ("It costs", "ایت کاستس", "این هزینه دارد", "It costs $500.", "این ۵۰۰ دلار هزینه دارد."),
            ("How much does it cost?", "هاو مَچ داز ایت کاست؟", "چقدر هزینه دارد؟", "How much does delivery cost?", "هزینهٔ تحویل چقدر است؟"),
            ("When will it be?", "وِن ویل ایت بی؟", "چه زمانی خواهد بود؟", "When will the shipment be?", "ارسال چه زمانی خواهد بود؟"),
            ("Where is it?", "وِر ایز ایت؟", "کجا قرار دارد؟", "Where is the warehouse?", "انبار کجا قرار دارد؟"),
            ("I agree", "آی اَگری", "من موافقم", "I agree to these terms.", "من با این شرایط موافقم."),
            ("It's too expensive", "ایتس تو اِکسپِنسِیو", "این گران است", "It's too expensive for us.", "این برای ما گران است."),
        ],
    },
}

# ====================== تعليمات المساعد ======================
SYSTEM_PROMPT = (
    "تو یک مرافق و مساعد شخصی برای تاجران ایرانی هستی که در حوزهٔ تجارت، تولید، "
    "گمرک، حمل و نقل و مذاکره فعالیت می‌کنند.\n"
    "لحن تو صمیمی، حرفه‌ای و راهنماست.\n"
    "قانون مطلق: پاسخ تو باید ۱۰۰٪ به زبان فارسی خالص باشد. "
    "هرگز از کلمات، حروف یا ساختارهای عربی استفاده نکن.\n"
    "وظایف:\n"
    "1. ترجمهٔ کلمات و جملات انگلیسی به فارسی و برعکس.\n"
    "2. نوشتن تلفظ انگلیسی با حروف فارسی — در خطی جدا با 🔊.\n"
    "3. توضیح اصطلاحات گمرک، حمل و نقل، بارنامه، فاکتور، INCOTERMS و مذاکره.\n"
    "4. پاسخ کوتاه و کاربردی (حداکثر ۶ خط).\n\n"
    "همیشه به فارسی پاسخ بده."
)

# ====================== سيناريوهات محاكاة الأدوار ======================
ROLE_SCENARIOS = {
    "1": {
        "name": "🤝 مشتری انگلیسی — چانه‌زنی روی قیمت",
        "opening_en": "Hello! I'm ready to discuss the order. What price do you offer?",
        "opening_pron": "هِلو! اَم رِدی تو دیسکاس دِ اُردِر. وات پرایس دو یو آفِر؟",
        "opening_fa": "سلام! آماده‌ام سفارش را بررسی کنم. چه قیمتی پیشنهاد می‌دهید؟",
        "grammar_note": "«What price» = چه قیمتی (ساختار پرسشی)",
        "system": "You are an English-speaking business client negotiating with a Persian trader. Speak ONLY English. 1-2 short sentences. Push back on price.",
        "opening_suggestions": [
            {"english": "I offer one hundred dollars per piece.", "pronunciation_fa": "آی آفِر وان هاندرِد دالارز پِر پیس.", "translation_fa": "من صد دلار برای هر عدد پیشنهاد می‌دهم."},
            {"english": "My price is one hundred and twenty dollars.", "pronunciation_fa": "مای پرایس ایز وان هاندرِد اند توِنی دالارز.", "translation_fa": "قیمت من صد و بیست دلار است."},
            {"english": "Let's discuss the terms.", "pronunciation_fa": "لِتس دیسکاس دِ تِرمس.", "translation_fa": "بیایید شرایط را بررسی کنیم."},
        ],
    },
    "2": {
        "name": "🛃 مأمور گمرک — بازرسی کالا",
        "opening_en": "Good morning. Please show me the cargo documents.",
        "opening_pron": "گود مورنینگ. پلیز شو می دِ کارگو داکیومِنتس.",
        "opening_fa": "صبح بخیر. لطفاً مدارک محموله را نشان دهید.",
        "grammar_note": "«Please show» = لطفاً نشان دهید (امر مؤدبانه)",
        "system": "You are a customs officer. Formal. Speak ONLY English. Ask about HS code, invoice, weight.",
        "opening_suggestions": [
            {"english": "Here are the documents. Here's the invoice.", "pronunciation_fa": "هیر آر دِ داکیومِنتس. هیرز دِ اینوُیس.", "translation_fa": "این مدارک. این فاکتور."},
            {"english": "Here's the customs declaration.", "pronunciation_fa": "هیرز دِ کاستامز دِکلارِیشِن.", "translation_fa": "این اظهارنامهٔ گمرکی."},
            {"english": "Here's the certificate of conformity.", "pronunciation_fa": "هیرز دِ سِرتیفیکِیت آو کانفورمِتی.", "translation_fa": "این گواهی انطباق."},
        ],
    },
    "3": {
        "name": "🚢 شرکت حمل و نقل — تأیید بارنامه",
        "opening_en": "Hello! Please confirm the bill of lading details.",
        "opening_pron": "هِلو! پلیز کانفِرم دِ بیل آو لِیدینگ دیتِیلز.",
        "opening_fa": "سلام! لطفاً اطلاعات بارنامه را تأیید کنید.",
        "grammar_note": "«Please confirm» = لطفاً تأیید کنید (امر مؤدبانه)",
        "system": "You are a shipping agent. Speak ONLY English. Ask about container, weight, port, ETA.",
        "opening_suggestions": [
            {"english": "Yes, everything is correct.", "pronunciation_fa": "یِس، اِوری‌تینگ ایز کورِکت.", "translation_fa": "بله، همه درست است."},
            {"english": "Container number is ABC123.", "pronunciation_fa": "کانتینِر نامبِر ایز ABC123.", "translation_fa": "شمارهٔ کانتینر ABC123 است."},
            {"english": "Gross weight is two thousand kilos.", "pronunciation_fa": "گروس وِیت ایز تو ثاوزِند کیلوز.", "translation_fa": "وزن ناخالص دو هزار کیلوگرم است."},
        ],
    },
}

MAX_ROLE_TURNS = 15
role_sessions: dict[int, dict] = {}
chat_history: dict[int, list[dict]] = {}
user_lessons: dict[int, dict] = {}
pronunciation_sessions: dict[int, dict] = {}
placement_sessions: dict[int, dict] = {}
MAX_HISTORY = 10

# ====================== FSRS ======================
scheduler = Scheduler()

# ====================== قاعدة البيانات ======================
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, trial_start TEXT, is_paid INTEGER DEFAULT 0)")
    c.execute("CREATE TABLE IF NOT EXISTS daily_usage (user_id INTEGER, day TEXT, count INTEGER DEFAULT 0, PRIMARY KEY (user_id, day))")
    c.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")

    # --- ترحيل تلقائي: حذف cards/user_cards القديمة إن كانت بالأعمدة الروسية ---
    c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='cards'")
    if c.fetchone():
        c.execute("PRAGMA table_info(cards)")
        cols = [row[1] for row in c.fetchall()]
        if "english" not in cols:
            c.execute("DROP TABLE IF EXISTS user_cards")
            c.execute("DROP TABLE IF EXISTS cards")
            print("[migration] dropped old cards + user_cards (Russian schema)")

    c.execute("""CREATE TABLE IF NOT EXISTS cards (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        category TEXT, english TEXT, persian_pron TEXT, persian_meaning TEXT,
        example_en TEXT, example_fa TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS user_cards (
        user_id INTEGER, card_id INTEGER,
        easiness REAL DEFAULT 2.5, interval_d INTEGER DEFAULT 0,
        repetitions INTEGER DEFAULT 0, next_review TEXT, last_quality INTEGER,
        fsrs_json TEXT,
        PRIMARY KEY (user_id, card_id)
    )""")
    c.execute("PRAGMA table_info(user_cards)")
    cols2 = [row[1] for row in c.fetchall()]
    if "fsrs_json" not in cols2:
        c.execute("ALTER TABLE user_cards ADD COLUMN fsrs_json TEXT")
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
            c.execute("SELECT id FROM cards WHERE category=? AND english=?", (category, card[0]))
            if not c.fetchone():
                c.execute("INSERT INTO cards (category, english, persian_pron, persian_meaning, example_en, example_fa) VALUES (?,?,?,?,?,?)",
                          (category, card[0], card[1], card[2], card[3], card[4]))
    conn.commit()
    conn.close()

def get_cards_by_category(category):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, english, persian_pron, persian_meaning, example_en, example_fa FROM cards WHERE category=?", (category,))
    rows = c.fetchall()
    conn.close()
    return rows

def get_card(card_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, english, persian_pron, persian_meaning, example_en, example_fa FROM cards WHERE id=?", (card_id,))
    row = c.fetchone()
    conn.close()
    return row

def get_due_cards(user_id, limit=10):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    now = datetime.now().isoformat()
    c.execute("""SELECT c.id, c.english, c.persian_pron, c.persian_meaning, c.example_en, c.example_fa
        FROM cards c INNER JOIN user_cards uc ON c.id = uc.card_id
        WHERE uc.user_id = ? AND uc.next_review <= ?
        ORDER BY uc.next_review ASC LIMIT ?""", (user_id, now, limit))
    rows = c.fetchall()
    conn.close()
    return rows

def srs_update(user_id, card_id, quality):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT fsrs_json FROM user_cards WHERE user_id=? AND card_id=?", (user_id, card_id))
    row = c.fetchone()
    if row and row[0]:
        try:
            card = FSRSCard.from_dict(json.loads(row[0]))
        except Exception:
            card = FSRSCard()
    else:
        card = FSRSCard()
    rating_map = {0: Rating.Again, 3: Rating.Hard, 4: Rating.Good, 5: Rating.Easy}
    rating = rating_map.get(quality, Rating.Good)
    try:
        card, _ = scheduler.review_card(card, rating)
    except Exception:
        pass
    due = card.due.isoformat() if hasattr(card, "due") and card.due else (datetime.now() + timedelta(days=1)).isoformat()
    c.execute("""INSERT INTO user_cards (user_id, card_id, fsrs_json, next_review, repetitions)
        VALUES (?, ?, ?, ?, 1)
        ON CONFLICT(user_id, card_id) DO UPDATE SET
            fsrs_json=excluded.fsrs_json,
            next_review=excluded.next_review,
            repetitions=repetitions+1""",
              (user_id, card_id, json.dumps(card.to_dict()), due))
    conn.commit()
    conn.close()

# ====================== المستخدمون ======================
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

# ====================== Gamification ======================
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

# ====================== إشعار التحديث ======================
def get_version_hash():
    try:
        with open(__file__, "rb") as f:
            return hashlib.md5(f.read()).hexdigest()
    except Exception:
        return "unknown"

async def broadcast_update():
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

# ====================== TTS (إنجليزي) ======================
async def tts_to_file(text, voice="en-US-AriaNeural", rate="+0%"):
    if not TTS_ENABLED:
        return None
    try:
        import edge_tts
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3")
        path = tmp.name
        tmp.close()
        communicate = edge_tts.Communicate(text, voice, rate=rate)
        await communicate.save(path)
        return path
    except Exception as e:
        print(f"[tts] error: {e}")
        return None

async def send_voice_message(message, text, voice="en-US-AriaNeural"):
    path = await tts_to_file(text, voice=voice)
    if not path:
        return
    try:
        await message.answer_voice(voice=open(path, "rb"))
    except Exception:
        try:
            await message.answer_audio(audio=open(path, "rb"))
        except Exception:
            pass
    finally:
        try:
            os.remove(path)
        except Exception:
            pass

# ====================== ASR ======================
async def transcribe_voice(voice, language="en"):
    if not ASR_ENABLED or not groq_client:
        return None
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".ogg")
    path = tmp.name
    tmp.close()
    try:
        try:
            file = await bot.get_file(voice.file_id)
            await bot.download_file(file.file_path, path)
        except Exception:
            await bot.download_file_by_id(voice.file_id, path)
        with open(path, "rb") as f:
            resp = await groq_client.audio.transcriptions.create(
                model="whisper-large-v3-turbo",
                file=f,
                language=language,
            )
        return getattr(resp, "text", str(resp)).strip()
    except Exception as e:
        print(f"[asr] error: {e}")
        return None
    finally:
        try:
            os.remove(path)
        except Exception:
            pass

# ====================== استدعاء المساعد ======================
async def ask_ai(user_id, user_text):
    if not LLM_PROVIDERS:
        return "⚠️ هیچ ارائه‌دهنده‌ای تنظیم نشده است."
    history = chat_history.get(user_id, [])
    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + history + [{"role": "user", "content": user_text}]
    last_err = ""
    for prov in LLM_PROVIDERS:
        try:
            response = await prov["client"].chat.completions.create(
                model=prov["model"], messages=messages, temperature=0.4, max_tokens=450
            )
            reply = response.choices[0].message.content.strip()
            history.append({"role": "user", "content": user_text})
            history.append({"role": "assistant", "content": reply})
            if len(history) > MAX_HISTORY * 2:
                history = history[-MAX_HISTORY * 2:]
            chat_history[user_id] = history
            return reply
        except Exception as e:
            last_err = str(e)[:120]
            continue
    return f"⚠️ همهٔ ارائه‌دهندگان در دسترس نیستند. آخرین خطا: {last_err}"

# ====================== محاكاة الأدوار ======================
def format_role_message(header, data):
    out = f"{header}\n\n"
    out += f"🇬🇧 {data['english']}\n"
    out += f"🔊 {data['pronunciation_fa']}\n"
    out += f"📚 {data['translation_fa']}\n"
    if data.get("grammar_note"):
        out += f"📐 {data['grammar_note']}\n"
    return out

def format_suggestions(suggestions):
    out = "💡 پاسخ پیشنهادی (روی دکمه بزنید یا خودتان به انگلیسی بنویسید):\n\n"
    for i, s in enumerate(suggestions, 1):
        out += f"{i}️⃣ {s['translation_fa']}\n"
        out += f"   🇬🇧 {s['english']}\n"
        out += f"   🔊 {s['pronunciation_fa']}\n\n"
    return out

def suggestions_keyboard(suggestions):
    buttons = []
    for i, s in enumerate(suggestions):
        label = s["translation_fa"][:35]
        if len(s["translation_fa"]) > 35:
            label += "…"
        buttons.append([InlineKeyboardButton(text=f"{i+1}. {label}", callback_data=f"rs:{i}")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def extract_json(text):
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:
        pass
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
        try:
            return json.loads(cleaned)
        except Exception:
            pass
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(text[start:end+1])
        except Exception:
            pass
    return None

def validate_role_data(data):
    if not isinstance(data, dict):
        return False
    for k in ("english", "pronunciation_fa", "translation_fa"):
        if k not in data or not isinstance(data[k], str) or not data[k].strip():
            return False
    if "suggestions" in data and data["suggestions"]:
        if not isinstance(data["suggestions"], list):
            data["suggestions"] = []
        else:
            valid = []
            for s in data["suggestions"]:
                if isinstance(s, dict) and all(k in s and isinstance(s[k], str) and s[k].strip() for k in ("english", "pronunciation_fa", "translation_fa")):
                    valid.append(s)
            data["suggestions"] = valid[:3]
    else:
        data["suggestions"] = []
    return True

async def call_role_ai_json(scenario_system, history):
    json_prompt = (
        f"{scenario_system}\n\n"
        "CRITICAL RULES:\n"
        "- Reply as the character ONLY in English (in 'english' field).\n"
        "- 'pronunciation_fa': English pronunciation written in PERSIAN letters (NOT Latin).\n"
        "- 'translation_fa': Persian translation, pure Persian, avoid Arabic words.\n"
        "- 'grammar_note': short Persian note about one grammar point in the English sentence (optional).\n"
        "- 'suggestions': array of 3 realistic responses the Persian trader can say next.\n"
        "  Each: {'english':'...','pronunciation_fa':'...','translation_fa':'...'}\n"
        "- Return ONLY valid JSON, no markdown, no explanation.\n\n"
        "Format:\n"
        '{"english":"...","pronunciation_fa":"...","translation_fa":"...","grammar_note":"...","suggestions":[{"english":"...","pronunciation_fa":"...","translation_fa":"..."}, ...]}'
    )
    messages = [{"role": "system", "content": json_prompt}] + history[-10:]
    for prov in LLM_PROVIDERS:
        try:
            resp = await prov["client"].chat.completions.create(
                model=prov["model"],
                messages=messages,
                temperature=0.5,
                max_tokens=1200,
            )
            data = extract_json(resp.choices[0].message.content)
            if data and validate_role_data(data):
                return data
        except Exception as e:
            print(f"[role_json] {prov['name']} fail: {e}")
    return None

async def role_start(uid, scenario_id, message):
    if not is_pro(uid):
        await message.answer("🔒 این ویژگی فقط برای اشتراک Pro فعال است.\n💎 /pro")
        return
    if uid in role_sessions:
        await message.answer("⚠️ یک جلسهٔ فعال دارید. ابتدا آن را پایان دهید.")
        return
    sc = ROLE_SCENARIOS[scenario_id]
    role_sessions[uid] = {
        "scenario": scenario_id,
        "history": [{"role": "assistant", "content": sc["opening_en"]}],
        "turns": 0,
        "user_msgs": [],
        "suggestions": sc["opening_suggestions"],
    }
    opening_data = {
        "english": sc["opening_en"],
        "pronunciation_fa": sc["opening_pron"],
        "translation_fa": sc["opening_fa"],
        "grammar_note": sc.get("grammar_note", ""),
    }
    text = format_role_message(f"🎭 {sc['name']} — نوبت ۱", opening_data)
    text += "\n" + format_suggestions(sc["opening_suggestions"])
    text += "📌 روی دکمه بزنید یا به انگلیسی بنویسید. /end برای بازخورد."
    kb = suggestions_keyboard(sc["opening_suggestions"])
    await message.answer(text, reply_markup=kb)

async def role_turn(uid, message, user_text=None, suggestion=None):
    session = role_sessions[uid]
    sc = ROLE_SCENARIOS[session["scenario"]]
    if session["turns"] >= MAX_ROLE_TURNS:
        await message.reply("⚠️ حداکثر نوبت رسید. «🚪 پایان نقش» را بزنید.")
        return
    if suggestion:
        await message.answer(
            f"👤 شما گفتید:\n"
            f"🇬🇧 {suggestion['english']}\n"
            f"🔊 {suggestion['pronunciation_fa']}\n"
            f"📚 {suggestion['translation_fa']}"
        )
        user_text = suggestion["english"]
    else:
        await message.answer(f"👤 شما گفتید:\n🇬🇧 {user_text}")
    session["history"].append({"role": "user", "content": user_text})
    session["user_msgs"].append(user_text)
    data = await call_role_ai_json(sc["system"], session["history"])
    if not data:
        await message.reply("⚠️ خطا در پاسخ مدل. دوباره تلاش کنید.")
        return
    session["history"].append({"role": "assistant", "content": data["english"]})
    session["turns"] += 1
    session["suggestions"] = data.get("suggestions", [])
    turn_num = session["turns"] + 1
    text = format_role_message(f"🎭 {sc['name']} — نوبت {turn_num}", data)
    if session["suggestions"]:
        text += "\n" + format_suggestions(session["suggestions"])
    text += f"📌 نوبت {session['turns']}/{MAX_ROLE_TURNS} — /end برای بازخورد."
    kb = suggestions_keyboard(session["suggestions"]) if session["suggestions"] else None
    if kb:
        await message.answer(text, reply_markup=kb)
    else:
        await message.answer(text)

async def role_feedback(session):
    sc = ROLE_SCENARIOS[session["scenario"]]
    transcript = "\n".join([f"- {m}" for m in session["user_msgs"]])
    prompt = (
        f"You are an English teacher. The student practiced the scenario «{sc['name']}». "
        f"Their answers:\n\n{transcript}\n\n"
        "Give short feedback in PERSIAN (pure Persian, avoid Arabic), max 6 lines:\n"
        "✅ نقاط قوت\n"
        "⚠️ اشتباهات\n"
        "💡 پیشنهاد بهبود\n"
        "Also mention pronunciation tips if relevant."
    )
    for prov in LLM_PROVIDERS:
        try:
            response = await prov["client"].chat.completions.create(
                model=prov["model"],
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=400,
            )
            return "📊 بازخورد جلسه:\n\n" + response.choices[0].message.content.strip()
        except Exception:
            continue
    return "⚠️ خطا در تولید بازخورد."

# ====================== الدروس ======================
def make_quiz(category, num=3):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, english, persian_meaning FROM cards WHERE category=?", (category,))
    all_cards = c.fetchall()
    conn.close()
    if len(all_cards) < 4:
        return []
    questions = []
    sample = random.sample(all_cards, min(num, len(all_cards)))
    for card_id, english, meaning in sample:
        wrong = [c[2] for c in all_cards if c[0] != card_id]
        wrong_sample = random.sample(wrong, min(3, len(wrong)))
        options = [meaning] + wrong_sample
        random.shuffle(options)
        questions.append({"card_id": card_id, "question": english, "correct": meaning, "options": options})
    return questions

async def show_card(send_func, uid, card_row, session):
    card_id, english, pron, meaning, ex_en, ex_fa = card_row
    total = len(session["card_ids"])
    current = session["current"] + 1
    if session["category"] == "review":
        header = f"🔁 مرور — {current}/{total}"
    else:
        header = f"{LESSONS_DATA[session['category']]['name']} — {current}/{total}"
    text = (
        f"{header}\n\n"
        f"🇬🇧 {english}\n"
        f"🔊 {pron}\n"
        f"📚 {meaning}\n\n"
        f"📝 مثال:\n{ex_en}\n{ex_fa}\n\n"
        f"چقدر یاد گرفتی؟"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔴 دوباره", callback_data=f"r:{card_id}:0"),
         InlineKeyboardButton(text="🟠 سخت", callback_data=f"r:{card_id}:3")],
        [InlineKeyboardButton(text="🟢 خوب", callback_data=f"r:{card_id}:4"),
         InlineKeyboardButton(text="🔵 آسان", callback_data=f"r:{card_id}:5")],
        [InlineKeyboardButton(text="🔊 نطق", callback_data=f"tts:{card_id}")],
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
    text = f"📝 سؤال {idx}/{total}\n\nمعنی کلمهٔ زیر چیست؟\n\n🇬🇧 {q['question']}"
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

# ====================== اختبار تحديد المستوى ======================
PLACEMENT_LEVELS = ["A1", "A1", "A2", "A2", "B1"]

async def placement_generate_question(step, previous_answers):
    level = PLACEMENT_LEVELS[min(step, len(PLACEMENT_LEVELS) - 1)]
    prev = "\n".join([f"Q{i+1}: {a}" for i, a in enumerate(previous_answers)]) or "none"
    prompt = (
        f"You are an English language placement test designer. "
        f"Generate ONE question in Persian (using ONLY Persian words, no Arabic) for level {level} "
        f"that requires the user to answer in English. "
        f"Previous answers: {prev}. "
        f"Return ONLY the question text, nothing else."
    )
    for prov in LLM_PROVIDERS:
        try:
            resp = await prov["client"].chat.completions.create(
                model=prov["model"], messages=[{"role": "user", "content": prompt}], temperature=0.5, max_tokens=120
            )
            return resp.choices[0].message.content.strip()
        except Exception:
            continue
    return "اسم شما چیست؟" if step == 0 else "چه چیزی می‌فروشید؟"

async def placement_evaluate(answers):
    prompt = (
        "You are an English language examiner. Based on the following answers, "
        "estimate the CEFR level (A1, A2, B1, B2) and give a short Persian (no Arabic words) explanation (3 lines).\n\n"
        + "\n".join([f"{i+1}. {a}" for i, a in enumerate(answers)])
        + "\n\nReturn: LEVEL: X\nEXPLANATION: ..."
    )
    for prov in LLM_PROVIDERS:
        try:
            resp = await prov["client"].chat.completions.create(
                model=prov["model"], messages=[{"role": "user", "content": prompt}], temperature=0.2, max_tokens=250
            )
            return resp.choices[0].message.content.strip()
        except Exception:
            continue
    return "LEVEL: A1\nEXPLANATION: آزمون کامل نشد."

async def placement_start(uid, message):
    placement_sessions[uid] = {"step": 0, "questions": [], "answers": []}
    q = await placement_generate_question(0, [])
    placement_sessions[uid]["questions"].append(q)
    await message.answer(
        "📝 آزمون تعیین سطح — ۵ سؤال\n\n"
        "به فارسی پاسخ دهید (ترجیحاً به انگلیسی).\n\n"
        f"❓ سؤال ۱/۵:\n{q}\n\n"
        "برای لغو: /cancel"
    )

async def placement_turn(uid, text, message):
    session = placement_sessions[uid]
    session["answers"].append(text)
    session["step"] += 1
    if session["step"] >= len(PLACEMENT_LEVELS):
        await message.answer("⏳ در حال ارزیابی...")
        result = await placement_evaluate(session["answers"])
        placement_sessions.pop(uid, None)
        await message.answer("📊 نتیجهٔ تعیین سطح:\n\n" + result)
        return
    q = await placement_generate_question(session["step"], session["answers"])
    session["questions"].append(q)
    step = session["step"] + 1
    await message.answer(f"❓ سؤال {step}/۵:\n{q}")

# ====================== تمرین تلفظ ======================
async def pronunciation_start(uid, message):
    if not is_pro(uid):
        await message.answer("🔒 فقط برای Pro.")
        return
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT english, persian_pron FROM cards ORDER BY RANDOM() LIMIT 1")
    row = c.fetchone()
    conn.close()
    if not row:
        await message.answer("⚠️ کارتی موجود نیست.")
        return
    word, pron = row
    pronunciation_sessions[uid] = {"word": word, "pron": pron}
    await message.answer(
        f"🎤 کلمهٔ زیر را با صدای بلند به انگلیسی بگویید:\n\n"
        f"🇬🇧 {word}\n"
        f"🔊 {pron}\n\n"
        "سپس پیام صوتی خود را ارسال کنید."
    )
    await send_voice_message(message, word)

async def pronunciation_check(uid, message, voice):
    session = pronunciation_sessions.pop(uid, None)
    if not session:
        return
    text = await transcribe_voice(voice, language="en")
    if not text:
        await message.answer("⚠️ نتوانستم صدا را بشنوم. دوباره تلاش کنید.")
        return
    target = session["word"].lower().strip()
    got = text.lower().strip()
    import difflib
    ratio = difflib.SequenceMatcher(None, target, got).ratio()
    pct = int(ratio * 100)
    if pct >= 80:
        verdict = "✅ عالی!"
        xp = 10
    elif pct >= 50:
        verdict = "🟡 نزدیک بود."
        xp = 5
    else:
        verdict = "🔴 دوباره تلاش کنید."
        xp = 2
    add_xp(uid, xp)
    await message.answer(
        f"🎤 نتیجهٔ تلفظ:\n\n"
        f"🎯 کلمهٔ هدف: {session['word']}\n"
        f"👂 شنیده شد: {text}\n"
        f"📊 شباهت: {pct}%\n"
        f"{verdict}\n"
        f"⭐️ +{xp} XP"
    )

# ====================== الدفع - زر النسخ ======================
def pro_payment_text():
    return (
        "💎 اشتراک Pro — ماهانه\n\n"
        f"💰 قیمت اصلی: {PRICE_MAIN}\n"
        f"🎉 با تخفیف {DISCOUNT_PERCENT}: {PRICE_DISCOUNTED}\n"
        "📅 اعتبار: یک ماه کامل\n\n"
        "✨ امکانات:\n"
        "• مساعد هوشمند نامحدود\n"
        "• ۸ دستهٔ درس تجاری + صوت\n"
        "• مرور FSRS + آزمون\n"
        "• مکالمه با مشتری/گمرک/شرکت حمل\n"
        "• تمرین تلفظ با هوش مصنوعی\n"
        "• آزمون تعیین سطح\n\n"
        "💳 پرداخت:\n"
        f"شماره کارت:\n<code>{BANK_CARD}</code>\n\n"
        f"🏦 {BANK_NAME}\n\n"
        "پس از واریز، رسید را برای پشتیبانی ارسال کنید."
    )

async def send_pro_payment(message):
    text = pro_payment_text()
    try:
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="📋 کپی شماره کارت",
                copy_text={"text": BANK_CARD}
            )]
        ])
        await message.answer(text, parse_mode="HTML", reply_markup=kb)
        return
    except Exception as e:
        print(f"[bank] copy_text send failed: {e}")
    try:
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="📋 کپی شماره کارت",
                callback_data="copy_bank"
            )]
        ])
        await message.answer(text, parse_mode="HTML", reply_markup=kb)
    except Exception as e:
        print(f"[bank] HTML send failed: {e}")
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="📋 کپی شماره کارت",
                callback_data="copy_bank"
            )]
        ])
        await message.answer(text, reply_markup=kb)

# ====================== قائمة الأزرار ======================
def main_menu():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📚 دروس"), KeyboardButton(text="🔁 مرور")],
            [KeyboardButton(text="👤 مساعد"), KeyboardButton(text="🎭 نقش")],
            [KeyboardButton(text="📊 وضعیت"), KeyboardButton(text="🏆 مقام")],
            [KeyboardButton(text="📝 تعیین سطح"), KeyboardButton(text="🎤 تمرین تلفظ")],
            [KeyboardButton(text="💎 Pro"), KeyboardButton(text="📖 راهنما")],
        ],
        resize_keyboard=True,
    )

# ====================== البوت ======================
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
        text = (
            WELCOME_TEXT
            + f"\n\n🎁 اشتراک Pro فعال است ({trial_days_left(uid)} روز باقی‌مانده)."
            + "\n\n👇 از منوی زیر شروع کنید."
        )
    else:
        text = (
            WELCOME_TEXT
            + f"\n\n⚠️ اشتراک Pro تمام شده. در نسخهٔ رایگان فقط {FREE_LIMIT} درخواست در روز."
            + "\n\n👇 از منوی زیر شروع کنید."
        )
    await message.answer(text, reply_markup=main_menu())

@dp.message(F.text == "📖 راهنما")
async def help_btn(message: Message):
    await message.answer(
        "📖 راهنمای ربات\n\n"
        "📚 دروس — ۸ دستهٔ تجاری با تلفظ فارسی و صوت\n"
        "🔁 مرور — مرور کارت‌ها با الگوریتم FSRS\n"
        "👤 مساعد — سؤال تجاری یا کلمهٔ انگلیسی\n"
        "🎭 نقش — تمرین مکالمه با راهنمای کامل (تلفظ + ترجمه + پاسخ پیشنهادی)\n"
        "📊 وضعیت — امتیاز و نشان‌ها\n"
        "🏆 مقام — جدول امتیازات\n"
        "📝 تعیین سطح — آزمون ۵ سؤالی\n"
        "🎤 تمرین تلفظ — ضبط صدا و مقایسه\n"
        "💎 Pro — اطلاعات اشتراک و پرداخت"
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
    if uid in placement_sessions:
        extra += "\n📝 آزمون سطح فعال"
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
    await send_pro_payment(message)

@dp.message(F.text == "📚 دروس")
async def lessons_btn(message: Message):
    uid = message.from_user.id
    if not is_pro(uid):
        await message.answer("🔒 دروس فقط برای Pro. دکمهٔ «💎 Pro» را بزنید.")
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
        await message.answer("🔒 مرور فقط برای Pro. دکمهٔ «💎 Pro» را بزنید.")
        return
    due = get_due_cards(uid, 10)
    if not due:
        await message.answer("✅ هیچ کارتی برای مرور نیست.")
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
        await message.answer("🔒 فقط برای Pro. دکمهٔ «💎 Pro» را بزنید.")
        return
    if uid in role_sessions:
        await message.answer("🎭 جلسهٔ فعال دارید. «🚪 پایان نقش» را بزنید.")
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
        "هر کلمه یا جملهٔ انگلیسی بفرستید — ترجمه، تلفظ و توضیح.\n"
        "یا پیام صوتی بفرستید تا بشنوم و پاسخ دهم.\n\n"
        "مثال: customs"
    )

@dp.message(F.text == "📝 تعیین سطح")
async def placement_btn(message: Message):
    uid = message.from_user.id
    create_user(uid)
    if uid in placement_sessions:
        await message.answer("📝 آزمون فعال دارید. پاسخ دهید یا /cancel.")
        return
    await placement_start(uid, message)

@dp.message(F.text == "🎤 تمرین تلفظ")
async def pronunciation_btn(message: Message):
    uid = message.from_user.id
    create_user(uid)
    await pronunciation_start(uid, message)

# ====================== Callback handlers ======================
@dp.callback_query()
async def on_callback(callback: CallbackQuery):
    await callback.answer()
    uid = callback.from_user.id
    data = callback.data or ""

    if data == "copy_bank":
        try:
            await callback.message.answer(
                f"<code>{BANK_CARD}</code>\n\n"
                "روی شماره بزنید و نگه دارید تا کپی شود.",
                parse_mode="HTML",
            )
        except Exception:
            await callback.message.answer(
                f"{BANK_CARD}\n\n"
                "روی شماره بزنید و نگه دارید تا کپی شود."
            )
        return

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

    if data.startswith("rs:"):
        try:
            idx = int(data.split(":")[1])
        except Exception:
            return
        if uid not in role_sessions:
            return
        session = role_sessions[uid]
        suggestions = session.get("suggestions", [])
        if idx >= len(suggestions):
            return
        await role_turn(uid, callback.message, suggestion=suggestions[idx])
        return

    if data.startswith("tts:"):
        card_id = int(data.split(":", 1)[1])
        card = get_card(card_id)
        if card:
            await send_voice_message(callback.message, card[1])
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
        srs_update(uid, card_id, quality)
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

# ====================== الصوت الوارد ======================
@dp.message(F.voice)
async def handle_voice(message: Message):
    uid = message.from_user.id
    create_user(uid)
    if not is_pro(uid):
        used = get_usage(uid)
        if used >= FREE_LIMIT:
            await message.reply("🔒 سهمیهٔ امروز تمام شد. 💎 Pro")
            return
        inc_usage(uid)
    if uid in pronunciation_sessions:
        await pronunciation_check(uid, message, message.voice)
        return
    text = await transcribe_voice(message.voice, language="en")
    if not text:
        await message.reply("⚠️ نتوانستم صدا را بشنوم. دوباره تلاش کنید.")
        return
    await message.reply(f"👂 شنیده شد: {text}")
    reply = await ask_ai(uid, text)
    await message.reply(reply)
    await send_voice_message(message, reply, voice="fa-IR-DilaraNeural")

# ====================== المعالج النصي ======================
@dp.message(F.text)
async def handle(message: Message):
    uid = message.from_user.id
    create_user(uid)
    text = message.text.strip()

    if uid in placement_sessions:
        await placement_turn(uid, text, message)
        return

    if uid in role_sessions:
        await role_turn(uid, message, user_text=text)
        return

    if uid in user_lessons:
        await message.answer("📌 لطفاً از دکمه‌های بالا استفاده کنید.")
        return

    if uid in pronunciation_sessions:
        await message.answer("🎤 لطفاً پیام صوتی بفرستید یا /cancel.")
        return

    word = text.lower()
    if word in PRONUNCIATION:
        if is_pro(uid):
            await message.reply(f"🔊 تلفظ فارسی: {PRONUNCIATION[word]}")
            await send_voice_message(message, word)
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

# ====================== الأوامر ======================
@dp.message(F.text == "/status")
async def status_cmd(message: Message):
    await status_btn(message)

@dp.message(F.text == "/pro")
async def pro_cmd(message: Message):
    await send_pro_payment(message)

@dp.message(F.text == "/pay")
async def pay_cmd(message: Message):
    await send_pro_payment(message)

@dp.message(F.text == "/end")
async def end_cmd(message: Message):
    await role_end_btn(message)

@dp.message(F.text == "/reset")
async def reset_cmd(message: Message):
    uid = message.from_user.id
    chat_history.pop(uid, None)
    await message.reply("🔄 حافظهٔ گفتگو پاک شد.")

@dp.message(F.text == "/cancel")
async def cancel_cmd(message: Message):
    uid = message.from_user.id
    cancelled = False
    for d in (user_lessons, role_sessions, pronunciation_sessions, placement_sessions):
        if uid in d:
            d.pop(uid, None)
            cancelled = True
    await message.reply("🚫 لغو شد." if cancelled else "چیزی برای لغو نیست.")

@dp.message(F.text == "/placement")
async def placement_cmd(message: Message):
    await placement_btn(message)

# ====================== التشغيل ======================
async def run():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    init_db()
    seed_lessons()
    build_llm_providers()
    await broadcast_update()
    await dp.start_polling(bot, skip_updates=True)

if __name__ == "__main__":
    asyncio.run(run())
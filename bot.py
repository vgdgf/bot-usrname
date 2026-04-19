import asyncio
import random
import string
import aiohttp
import aiosqlite
import logging
from aiogram import Bot, Dispatcher, types
from aiogram.utils import executor

# إعداد السجلات (Logging) لمراقبة ما يحدث في الخلفية
logging.basicConfig(level=logging.INFO)

TOKEN = "8521145993:AAFk5HmKIJ63DpUJgyQJjkAvQyCCPm08YFI"
bot = Bot(token=TOKEN)
dp = Dispatcher(bot)

# --- إعدادات متقدمة ---
MAX_CHECK = 5000
CONCURRENT_LIMIT = 20  # تقليل العدد لتجنب الحظر السريع
DELAY = 0.5 
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9"
}

# --- قاعدة البيانات ---
async def init_db():
    async with aiosqlite.connect("hunt.db") as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS inventory (
                username TEXT UNIQUE, 
                score INTEGER,
                found_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.commit()

# --- محرك التوليد الذكي ---
def generate_smart_username():
    v = "aeiou"
    c = "".join(set(string.ascii_lowercase) - set(v))
    nums = string.digits
    
    patterns = [
        lambda: f"{random.choice(c)}{random.choice(v)}{random.choice(c)}", # cvc (مثل: kat)
        lambda: f"{random.choice(c)}{random.choice(v)}{random.choice(nums)}", # cv# (مثل: ka1)
        lambda: "".join(random.choices(string.ascii_lowercase, k=4)), # 4 حروف عشوائية
        lambda: f"{random.choice(string.ascii_lowercase)}{'_'}{random.choice(string.ascii_lowercase)}{random.choice(nums)}" # a_b1
    ]
    return random.choice(patterns)()

# --- فحص التوفر ---
async def check_username(session, username):
    url = f"https://www.instagram.com/{username}/"
    try:
        async with session.get(url, headers=HEADERS, timeout=5) as resp:
            if resp.status == 404:
                return username, "available"
            elif resp.status == 429:
                return username, "rate_limit"
            else:
                return username, "taken"
    except Exception:
        return username, "error"

# --- حفظ النتائج ---
async def save_to_db(username, score):
    async with aiosqlite.connect("hunt.db") as db:
        try:
            await db.execute("INSERT OR IGNORE INTO inventory (username, score) VALUES (?, ?)", (username, score))
            await db.commit()
        except Exception as e:
            logging.error(f"DB Error: {e}")

# --- محرك البحث الرئيسي ---
async def hunting_engine(chat_id):
    await bot.send_message(chat_id, "🚀 انطلق المحرك... سيتم إخطارك عند صيد يوزر متاح.")
    
    found_count = 0
    checked_count = 0
    
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(limit=CONCURRENT_LIMIT)) as session:
        for _ in range(MAX_CHECK // CONCURRENT_LIMIT):
            batch = [generate_smart_username() for _ in range(CONCURRENT_LIMIT)]
            tasks = [check_username(session, u) for u in batch]
            
            results = await asyncio.gather(*tasks)
            
            for u, status in results:
                checked_count += 1
                if status == "available":
                    score = 10 if len(u) <= 4 else 5 # تقييم بسيط
                    await save_to_db(u, score)
                    await bot.send_message(chat_id, f"🎯 **صيد جديد!**\n\n👤 اليوزر: `{u}`\n🔥 القوة: {score}\n🔗 [الرابط](https://instagram.com/{u})", parse_mode="Markdown")
                    found_count += 1
                elif status == "rate_limit":
                    await bot.send_message(chat_id, "⚠️ تحذير: إنستجرام بدأ بحظر الطلبات (Rate Limit). سأنتظر 30 ثانية...")
                    await asyncio.sleep(30)
            
            await asyncio.sleep(DELAY)
            
    await bot.send_message(chat_id, f"✅ اكتملت العملية.\n🔍 تم فحص: {checked_count}\n💰 تم صيد: {found_count}")

# --- الأوامر ---
@dp.message_handler(commands=['start'])
async def cmd_start(m: types.Message):
    await m.reply("🤖 بوت الصيد الذكي جاهز.\n\n/hunt - لبدء الفحص\n/stats - لعرض المحفوظات")

@dp.message_handler(commands=['hunt'])
async def cmd_hunt(m: types.Message):
    asyncio.create_task(hunting_engine(m.chat.id))

@dp.message_handler(commands=['stats'])
async def cmd_stats(m: types.Message):
    async with aiosqlite.connect("hunt.db") as db:
        async with db.execute("SELECT username FROM inventory ORDER BY found_at DESC LIMIT 10") as cur:
            rows = await cur.fetchall()
    
    if not rows:
        return await m.reply("القائمة فارغة حالياً.")
    
    res = "\n".join([f"• `{r[0]}`" for r in rows])
    await m.reply(f"📦 **آخر 10 يوزرات تم صيدها:**\n{res}", parse_mode="Markdown")

if __name__ == "__main__":
    loop = asyncio.get_event_loop()
    loop.run_until_complete(init_db())
    executor.start_polling(dp, skip_updates=True)

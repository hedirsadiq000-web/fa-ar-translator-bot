import os
import sqlite3
import logging
from datetime import datetime
from openai import OpenAI
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, MessageHandler, filters, CallbackQueryHandler, ContextTypes

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

# Groq متوافق مع OpenAI SDK، نغير الرابط والموديل فقط
client = OpenAI(api_key=GROQ_API_KEY, base_url="https://api.groq.com/openai/v1")

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)

DB_FILE = "translations.db"

def init_db():
    conn = sqlite3.connect(DB_FILE)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS translations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            original TEXT, translated TEXT, src TEXT, tgt TEXT, ts TEXT
        )
    """)
    conn.commit()
    return conn

def detect_lang(text: str) -> tuple[str, str]:
    persian_chars = set("گچپژآؤئ")
    if any(c in persian_chars for c in text):
        return "fa", "ar"
    return "ar", "fa"

def contextual_translate(text: str, src: str, tgt: str) -> str:
    prompt = (
        f"أنت مترجم محترف بين {src} و{tgt}. ترجم النص التالي ترجمة طبيعية وسياقية "
        f"(تجنب الترجمة الحرفية أو الركيكة). حافظ على المعنى الحقيقي والنبرة اليومية. "
        f"أعد الترجمة فقط دون أي شرح أو هوامش.\n\nالنص: {text}"
    )
    res = client.chat.completions.create(
        model="llama-3.1-70b-versatile",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3
    )
    return res.choices[0].message.content.strip()

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    if not text: return

    src, tgt = detect_lang(text)
    try:
        translated = contextual_translate(text, src, tgt)
    except Exception as e:
        logging.error(f"Translation failed: {e}")
        await update.message.reply_text("⚠️ خطأ في الترجمة، حاول لاحقًا.")
        return

    conn = init_db()
    conn.execute("INSERT INTO translations (original, translated, src, tgt, ts) VALUES (?, ?, ?, ?, ?)",
                 (text, translated, src, tgt, datetime.now().strftime("%Y-%m-%d %H:%M")))
    conn.commit()
    conn.close()

    flag = "🇮🇷➜🇸🇦" if src == "fa" else "🇸🇦➜🇮🇷"
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("📜 سجل الترجمات", callback_data="show_history")]])
    await update.message.reply_text(f"{flag}\n{translated}", reply_markup=kb)

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.data == "show_history":
        conn = init_db()
        rows = conn.execute("SELECT original, translated, src, tgt, ts FROM translations ORDER BY id DESC LIMIT 15").fetchall()
        conn.close()
        if not rows:
            return await q.edit_message_text("📭 السجل فارغ بعد!")
        msg = "📖 *آخر 15 ترجمة:*\n\n"
        for o, t, s, tg, ts in rows:
            d = "🇮🇷➜🇸🇦" if s == "fa" else "🇸🇦➜🇮🇷"
            msg += f"🔹 {o}\n   ⬇️ {t} `{d}`\n   🕒 {ts}\n\n"
        await q.edit_message_text(msg, parse_mode="Markdown")

def main():
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.run_polling()

if __name__ == "__main__":
    main()
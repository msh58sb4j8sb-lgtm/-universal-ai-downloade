"""
بوت تيليجرام عالمي لتحميل الوسائط والتحليل الدراسي بالذكاء الاصطناعي.
- تحميل فيديو/صوت من YouTube/TikTok/Instagram/Facebook/X عبر yt-dlp + ffmpeg.
- تلخيص/فلاش كاردز/كويز/ملاحظات عبر Google Gemini.
- يعمل على أي خادم Linux فيه Python 3.10+ و ffmpeg.

تشغيل محلي:
    export BOT_TOKEN=...
    export GEMINI_API_KEY=...
    python bot.py
"""

import logging
import os
import sys
import traceback

import docx2txt
import google.generativeai as genai
import telebot
from pypdf import PdfReader
from telebot import types
from yt_dlp import YoutubeDL

# ---------- إعدادات ----------
BOT_TOKEN = os.environ.get("BOT_TOKEN")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")

if not BOT_TOKEN or not GEMINI_API_KEY:
    print("ERROR: set BOT_TOKEN and GEMINI_API_KEY env vars.", file=sys.stderr)
    sys.exit(1)

DOWNLOAD_DIR = os.environ.get("DOWNLOAD_DIR", "universal_bot_media")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-1.5-flash")
MAX_DOC_CHARS = int(os.environ.get("MAX_DOC_CHARS", "35000"))
# تيليجرام يقبل ملفات حتى 50MB عبر Bot API
MAX_UPLOAD_BYTES = 49 * 1024 * 1024

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("bot")

bot = telebot.TeleBot(BOT_TOKEN)
genai.configure(api_key=GEMINI_API_KEY)
ai_model = genai.GenerativeModel(GEMINI_MODEL)

YTDL_OPTIONS = {
    "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
    "outtmpl": f"{DOWNLOAD_DIR}/%(id)s.%(ext)s",
    "quiet": True,
    "no_warnings": True,
    "ignoreerrors": False,
    "noplaylist": True,
    "merge_output_format": "mp4",
}

user_sessions: dict[int, dict] = {}


# ---------- لوحات الأزرار ----------
def get_media_menu() -> types.InlineKeyboardMarkup:
    m = types.InlineKeyboardMarkup(row_width=2)
    m.add(
        types.InlineKeyboardButton("🎬 تحميل فيديو", callback_data="dl_video"),
        types.InlineKeyboardButton("🎵 تحويل MP3", callback_data="dl_audio"),
        types.InlineKeyboardButton("📝 تلخيص (AI)", callback_data="ai_video_summary"),
        types.InlineKeyboardButton("🗂️ فلاش كاردز", callback_data="ai_video_flash"),
    )
    return m


def get_doc_menu() -> types.InlineKeyboardMarkup:
    m = types.InlineKeyboardMarkup(row_width=1)
    m.add(
        types.InlineKeyboardButton("📝 تلخيص المستند", callback_data="doc_summary"),
        types.InlineKeyboardButton("❓ توليد كويز", callback_data="doc_quiz"),
        types.InlineKeyboardButton("🧠 ملاحظات وأسئلة", callback_data="doc_notes"),
    )
    return m


# ---------- أدوات مساعدة ----------
def safe_remove(path: str) -> None:
    try:
        if path and os.path.exists(path):
            os.remove(path)
    except Exception as e:
        log.warning("could not remove %s: %s", path, e)


def send_long_message(chat_id: int, text: str, prefix: str = "") -> None:
    """تيليجرام يحدّ الرسالة بـ 4096 حرفاً. نقسم النص إذا لزم."""
    full = f"{prefix}{text}" if prefix else text
    chunk = 3800
    for i in range(0, len(full), chunk):
        bot.send_message(chat_id, full[i : i + chunk], parse_mode="Markdown")


def extract_text_from_file(path: str, ext: str) -> str:
    if ext == ".pdf":
        reader = PdfReader(path)
        return "\n".join((p.extract_text() or "") for p in reader.pages)
    if ext == ".docx":
        return docx2txt.process(path) or ""
    if ext == ".txt":
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()
    return ""


# ---------- معالجة الرسائل ----------
@bot.message_handler(commands=["start", "help"])
def send_welcome(message: types.Message) -> None:
    welcome = (
        "🤖 *منصة المعالجة العالمية للوسائط والدراسة الذكية*\n\n"
        "📥 *المدعوم:*\n"
        "• 📱 YouTube / TikTok / Instagram / Facebook / X وغيرها.\n"
        "• 📄 ملفات PDF / DOCX / TXT.\n\n"
        "👇 أرسل رابطاً أو ملفاً للبدء."
    )
    bot.reply_to(message, welcome, parse_mode="Markdown")


@bot.message_handler(func=lambda m: True, content_types=["text", "document"])
def process_user_input(message: types.Message) -> None:
    chat_id = message.chat.id

    if message.content_type == "text":
        url = (message.text or "").strip()
        if not url.startswith(("http://", "https://")):
            bot.reply_to(message, "❌ أرسل رابطاً صحيحاً أو ملفاً (PDF/DOCX/TXT).")
            return
        user_sessions[chat_id] = {"type": "url", "data": url}
        bot.send_message(
            chat_id,
            "🎯 *تم رصد الرابط.* اختر الإجراء:",
            reply_markup=get_media_menu(),
            parse_mode="Markdown",
        )
        return

    # ملفات
    doc = message.document
    if not doc:
        return
    name = doc.file_name or "file"
    ext = os.path.splitext(name)[1].lower()
    if ext not in (".pdf", ".docx", ".txt"):
        bot.reply_to(message, "❌ مدعوم فقط: PDF / DOCX / TXT.")
        return

    try:
        file_info = bot.get_file(doc.file_id)
        downloaded = bot.download_file(file_info.file_path)
    except Exception as e:
        log.exception("download failed")
        bot.reply_to(message, f"❌ تعذّر تحميل الملف من تيليجرام: {e}")
        return

    file_path = os.path.join(DOWNLOAD_DIR, f"{doc.file_id}{ext}")
    with open(file_path, "wb") as f:
        f.write(downloaded)

    try:
        text = extract_text_from_file(file_path, ext)
    except Exception as e:
        log.exception("extract failed")
        bot.reply_to(message, f"❌ تعذّر قراءة المستند: {e}")
        safe_remove(file_path)
        return
    finally:
        safe_remove(file_path)

    if not text.strip():
        bot.reply_to(message, "⚠️ المستند فارغ أو لا يحتوي نصاً قابلاً للاستخراج.")
        return

    user_sessions[chat_id] = {"type": "document", "data": text, "name": name}
    bot.reply_to(
        message,
        f"📄 *تم استيراد* `{name}`. اختر الإجراء:",
        reply_markup=get_doc_menu(),
        parse_mode="Markdown",
    )


# ---------- تنفيذ الأزرار ----------
@bot.callback_query_handler(func=lambda c: True)
def execute_actions(call: types.CallbackQuery) -> None:
    chat_id = call.message.chat.id
    action = call.data
    session = user_sessions.get(chat_id)

    if not session:
        bot.answer_callback_query(call.id, "⚠️ انتهت الجلسة، أعد إرسال الرابط/الملف.")
        return

    bot.answer_callback_query(call.id, "⚡ جاري المعالجة...")
    status = bot.send_message(chat_id, "⏳ يرجى الانتظار...")

    try:
        if session["type"] == "url":
            handle_url_action(chat_id, status.message_id, session["data"], action)
        elif session["type"] == "document":
            handle_doc_action(chat_id, status.message_id, session["data"], action)
    except Exception as e:
        log.error("action %s failed: %s\n%s", action, e, traceback.format_exc())
        try:
            bot.edit_message_text(
                f"❌ فشل التنفيذ: {e}", chat_id, status.message_id
            )
        except Exception:
            bot.send_message(chat_id, f"❌ فشل التنفيذ: {e}")


def handle_url_action(chat_id: int, status_id: int, url: str, action: str) -> None:
    if action == "dl_video":
        bot.edit_message_text(
            "📥 جاري سحب الفيديو بأعلى جودة...", chat_id, status_id
        )
        filepath = None
        try:
            with YoutubeDL(YTDL_OPTIONS) as ydl:
                info = ydl.extract_info(url, download=True)
                filepath = ydl.prepare_filename(info)
                # إذا اندمج إلى mp4
                base, _ = os.path.splitext(filepath)
                if os.path.exists(base + ".mp4"):
                    filepath = base + ".mp4"

            size = os.path.getsize(filepath)
            if size > MAX_UPLOAD_BYTES:
                bot.edit_message_text(
                    f"⚠️ حجم الفيديو {size / 1024 / 1024:.1f}MB يتجاوز حدّ تيليجرام (50MB). "
                    "جرّب جودة أقل أو حمّل الصوت فقط.",
                    chat_id,
                    status_id,
                )
                return

            bot.edit_message_text("📤 جاري الرفع...", chat_id, status_id)
            with open(filepath, "rb") as f:
                bot.send_video(
                    chat_id,
                    f,
                    caption="🎬 تم التحميل بدون علامة مائية.",
                    supports_streaming=True,
                )
        finally:
            safe_remove(filepath)

    elif action == "dl_audio":
        bot.edit_message_text("🎵 جاري استخراج الصوت MP3...", chat_id, status_id)
        audio_opts = {
            **YTDL_OPTIONS,
            "format": "bestaudio/best",
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ],
        }
        filepath = None
        try:
            with YoutubeDL(audio_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                raw = ydl.prepare_filename(info)
                base, _ = os.path.splitext(raw)
                filepath = base + ".mp3"

            if not os.path.exists(filepath):
                raise RuntimeError("ffmpeg لم يُنتج ملف MP3. تأكّد من تثبيت ffmpeg.")

            size = os.path.getsize(filepath)
            if size > MAX_UPLOAD_BYTES:
                bot.edit_message_text(
                    f"⚠️ حجم الصوت {size / 1024 / 1024:.1f}MB يتجاوز 50MB.",
                    chat_id,
                    status_id,
                )
                return

            with open(filepath, "rb") as f:
                bot.send_audio(chat_id, f, caption="🎵 تم الاستخراج بنجاح.")
        finally:
            safe_remove(filepath)

    elif action in ("ai_video_summary", "ai_video_flash"):
        bot.edit_message_text("🧠 جاري التحليل بالذكاء الاصطناعي...", chat_id, status_id)
        with YoutubeDL({"quiet": True, "no_warnings": True}) as ydl:
            info = ydl.extract_info(url, download=False)
        title = info.get("title", "")
        desc = info.get("description", "") or ""
        if action == "ai_video_summary":
            prompt = (
                "حلّل بيانات الفيديو التالي ولخّصها بشكل دراسي احترافي مقسّم لنقاط "
                "واضحة باللغة العربية:\n"
                f"العنوان: {title}\nالوصف: {desc}"
            )
            header = "📝 *ملخص الفيديو:*\n\n"
        else:
            prompt = (
                "استخرج أهم المفاهيم وصُغها كبطاقات Flashcards (سؤال → جواب) "
                f"باللغة العربية:\n{title}\n{desc}"
            )
            header = "🗂️ *بطاقات المراجعة:*\n\n"
        resp = ai_model.generate_content(prompt)
        bot.delete_message(chat_id, status_id)
        send_long_message(chat_id, resp.text or "(لا يوجد ناتج)", header)


def handle_doc_action(chat_id: int, status_id: int, text: str, action: str) -> None:
    corpus = text[:MAX_DOC_CHARS]
    if action == "doc_summary":
        bot.edit_message_text("📝 جاري التلخيص...", chat_id, status_id)
        prompt = (
            "اقرأ النص التالي ولخّصه بنقاط وعناوين عريضة بالعربية للدارسين:\n\n"
            f"{corpus}"
        )
        header = "📋 *الملخص الشامل:*\n\n"
    elif action == "doc_quiz":
        bot.edit_message_text("❓ جاري توليد الكويز...", chat_id, status_id)
        prompt = (
            "بناءً على النص، أنشئ 5 أسئلة اختيار من متعدد بالعربية مع الإجابات "
            f"الصحيحة وشرح موجز:\n\n{corpus}"
        )
        header = "❓ *كويز تقييم الفهم:*\n\n"
    elif action == "doc_notes":
        bot.edit_message_text("🧠 جاري استخراج الملاحظات...", chat_id, status_id)
        prompt = (
            "استخرج أهم الملاحظات والأسئلة المحتملة من النص بالعربية بصيغة قائمة:\n\n"
            f"{corpus}"
        )
        header = "🧠 *الملاحظات والأسئلة:*\n\n"
    else:
        bot.edit_message_text("⚠️ إجراء غير معروف.", chat_id, status_id)
        return

    resp = ai_model.generate_content(prompt)
    bot.delete_message(chat_id, status_id)
    send_long_message(chat_id, resp.text or "(لا يوجد ناتج)", header)


# ---------- إقلاع ----------
if __name__ == "__main__":
    log.info("Bot starting (model=%s)...", GEMINI_MODEL)
    bot.infinity_polling(timeout=30, long_polling_timeout=30)

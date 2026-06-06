# 🤖 بوت تيليجرام للوسائط والدراسة الذكية

بوت Python يستقبل روابط فيديو (YouTube/TikTok/Instagram/Facebook/X) ومستندات
(PDF/DOCX/TXT)، ويقدّم:

- 🎬 تحميل الفيديو بأعلى جودة بدون علامة مائية (yt-dlp + ffmpeg).
- 🎵 استخراج صوت MP3 بجودة 192kbps.
- 📝 تلخيص الفيديو وبطاقات Flashcards عبر Google Gemini.
- 📋 تلخيص المستندات، توليد كويز، استخراج ملاحظات.

> ⚠️ ملاحظة: تيليجرام Bot API يحدّ حجم الرفع بـ **50MB** لكل ملف. لتجاوز هذا
> الحدّ، يلزم استخدام **Telegram Bot API الذاتي (Local Bot API Server)** —
> غير مضمّن هنا.

---

## 📋 المتطلبات

- Python 3.10 أو أحدث.
- `ffmpeg` مثبّت في النظام (للتحويل إلى MP3 ودمج جودات الفيديو).
- توكن بوت تيليجرام من [@BotFather](https://t.me/BotFather).
- مفتاح Gemini من [Google AI Studio](https://aistudio.google.com/app/apikey).

---

## 🖥️ التشغيل محلياً

```bash
# 1) ثبّت ffmpeg
sudo apt install ffmpeg                # Ubuntu/Debian
brew install ffmpeg                    # macOS

# 2) أنشئ بيئة افتراضية وثبّت المكتبات
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 3) صدّر المتغيرات
export BOT_TOKEN="123:ABC..."
export GEMINI_API_KEY="..."

# 4) شغّل
python bot.py
```

---

## 🐳 التشغيل عبر Docker (موصى به)

```bash
docker build -t telegram-bot .
docker run -d --name tg-bot --restart=always \
  -e BOT_TOKEN="123:ABC..." \
  -e GEMINI_API_KEY="..." \
  telegram-bot
```

---

## ☁️ النشر على Railway (الأسهل)

1. ارفع المجلد إلى GitHub.
2. اذهب إلى [railway.app](https://railway.app) → **New Project** → **Deploy
   from GitHub repo**.
3. Railway سيكتشف `Dockerfile` ويبني الصورة تلقائياً.
4. في **Variables** أضف:
   - `BOT_TOKEN`
   - `GEMINI_API_KEY`
5. اضغط **Deploy**. تابع السجلات من تبويب **Logs**.

> الخطة المجانية محدودة بساعات تنفيذ شهرية. للاستخدام الدائم اشترك بـ Hobby.

---

## ☁️ النشر على Render

1. ارفع المجلد إلى GitHub.
2. [render.com](https://render.com) → **New** → **Background Worker**.
3. اختر المستودع، Environment = **Docker**.
4. أضف نفس متغيّري البيئة.
5. اضغط **Create Worker**.

---

## 🖧 النشر على VPS Linux (Ubuntu 22.04) مع systemd

```bash
# 1) ثبّت الاعتماديات
sudo apt update
sudo apt install -y python3 python3-venv python3-pip ffmpeg git

# 2) انسخ المشروع
cd /opt
sudo git clone <your-repo>.git telegram-bot
cd telegram-bot

# 3) بيئة افتراضية
sudo python3 -m venv venv
sudo ./venv/bin/pip install -r requirements.txt

# 4) ملف الأسرار
sudo cp .env.example .env
sudo nano .env   # املأ القيم

# 5) خدمة systemd
sudo tee /etc/systemd/system/telegram-bot.service > /dev/null <<'EOF'
[Unit]
Description=Telegram Media & Study Bot
After=network.target

[Service]
Type=simple
WorkingDirectory=/opt/telegram-bot
EnvironmentFile=/opt/telegram-bot/.env
ExecStart=/opt/telegram-bot/venv/bin/python bot.py
Restart=always
RestartSec=5
User=root

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now telegram-bot
sudo systemctl status telegram-bot
sudo journalctl -u telegram-bot -f      # متابعة السجلات الحية
```

---

## 🛠️ استكشاف الأخطاء

| الخطأ | الحل |
|------|------|
| `ffmpeg لم يُنتج ملف MP3` | ثبّت `ffmpeg` وتأكّد أنه في `PATH`. |
| `حجم الفيديو يتجاوز 50MB` | جرّب الصوت فقط، أو حِدّ الجودة في `YTDL_OPTIONS`. |
| `429 Too Many Requests` من Gemini | أبطئ الاستخدام أو ارفع الكوتا. |
| البوت لا يردّ | تحقّق من السجلات (`journalctl` أو `docker logs`)، وصحّة `BOT_TOKEN`. |

---

## 🔒 ملاحظات أمان

- لا تشارك `BOT_TOKEN` ولا `GEMINI_API_KEY` ولا ترفعهما إلى GitHub.
- استخدم `.env` (محذوف من Git) أو متغيّرات بيئة المنصة.
- المستندات والفيديوهات تُحذف فور إرسالها للمستخدم.

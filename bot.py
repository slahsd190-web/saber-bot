import json
import re
import logging
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ChatPermissions
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes
from telegram.constants import ChatMemberStatus
import os
from dotenv import load_dotenv

load_dotenv()

with open("config.json", "r", encoding="utf-8") as f:
    CONFIG = json.load(f)

TOKEN = os.getenv("BOT_TOKEN")
ADMIN_IDS = [int(x) for x in os.getenv("ADMIN_IDS", "0").split(",") if x.strip()]
CHANNEL_ID = os.getenv("CHANNEL_ID", "@saber_courses")
GROUP_ID = os.getenv("GROUP_ID", "")

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

# ========== تخزين البيانات ==========
DRAFTS = {}
SCHEDULED_POSTS = []
INTERESTED_USERS = {}  # user_id: {"name": "", "last_contact": datetime, "followed_up": False}
STATS = {"messages": 0, "deleted_spam": 0, "posts_published": 0, "polls": 0}
FAQ = {
    "سعر": "الأسعار والتفاصيل بتختلف حسب الكورس. للتفاصيل كلم الدعم: https://t.me/salh926",
    "موعد": "مواعيد الكورسات بتعلن في القناة. تابع: https://t.me/saber_courses",
    "اشتراك": "للاشتراك والاستفسار كلم: https://t.me/salh926",
    "كورس": "الكورسات بتغطي الباطنة والطوارئ والعناية المركزة. للتفاصيل: https://t.me/salh926",
    "باطنة": "كورسات الباطنة بأسلوب كلينيكال عملي. للتفاصيل: https://t.me/salh926",
    "طوارئ": "كورسات الطوارئ والعناية المركزة. للتفاصيل: https://t.me/salh926",
}

ALLOWED_LINK_PATTERNS = [
    r"t\.me/saber_courses", r"t\.me/emergeshifts1", r"t\.me/salh926",
    r"telegram\.me/saber_courses", r"telegram\.me/emergeshifts1", r"telegram\.me/salh926",
]
BANNED_KEYWORDS = CONFIG["moderation"].get("banned_keywords", []) + ["crypto", "bitcoin", "forex", "استثمار"]

def is_allowed_link(text: str) -> bool:
    if not text:
        return True
    urls = re.findall(r'https?://\S+|t\.me/\S+|telegram\.me/\S+|www\.\S+', text, re.IGNORECASE)
    if not urls:
        return True
    for url in urls:
        if any(re.search(pat, url, re.IGNORECASE) for pat in ALLOWED_LINK_PATTERNS):
            continue
        return False
    return True

def has_banned_keyword(text: str) -> bool:
    if not text:
        return False
    return any(kw.lower() in text.lower() for kw in BANNED_KEYWORDS)

async def is_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    user = update.effective_user
    if user and user.id in ADMIN_IDS:
        return True
    try:
        member = await context.bot.get_chat_member(update.effective_chat.id, user.id)
        return member.status in [ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER]
    except:
        return False

async def notify_admins(context: ContextTypes.DEFAULT_TYPE, text: str):
    for admin_id in ADMIN_IDS:
        try:
            await context.bot.send_message(chat_id=admin_id, text=f"🔔 إشعار:\n{text}")
        except:
            pass

# ========== الحماية ==========
async def moderate_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    if not message or await is_admin(update, context):
        return

    STATS["messages"] += 1
    text = message.text or message.caption or ""
    user = message.from_user

    # حماية الحسابات الجديدة (أقل من يوم)
    if user and (datetime.now() - datetime.fromtimestamp(user.id >> 32)).days < 1:
        if not is_allowed_link(text) or has_banned_keyword(text):
            await message.delete()
            STATS["deleted_spam"] += 1
            return

    if CONFIG["moderation"]["block_unauthorized_links"] and not is_allowed_link(text):
        await message.delete()
        STATS["deleted_spam"] += 1
        await notify_admins(context, f"تم حذف رابط غير مصرح من {user.full_name if user else 'مجهول'}")
        return

    if CONFIG["moderation"]["block_spam_forwards"] and message.forward_origin:
        await message.delete()
        STATS["deleted_spam"] += 1
        return

    if has_banned_keyword(text):
        await message.delete()
        STATS["deleted_spam"] += 1
        return

    # رد تلقائي على الأسئلة الشائعة
    for keyword, reply in FAQ.items():
        if keyword in text:
            await message.reply_text(reply)
            break

# ========== الأوامر ==========
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    INTERESTED_USERS[user.id] = {
        "name": user.full_name,
        "last_contact": datetime.now(),
        "followed_up": False
    }
    await update.message.reply_text(
        f"أهلاً بيك في بوت {CONFIG['brand']}\n\n"
        "الأوامر:\n"
        "/post [موضوع] - توليد مسودة\n"
        "/list_scheduled - المنشورات المجدولة\n"
        "/stats - إحصائيات\n"
        "/followup - رسالة متابعة\n"
        "/daily_poll - استطلاع يومي"
    )

async def generate_post(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_admin(update, context):
        await update.message.reply_text("الأمر ده للأدمن بس.")
        return

    topic = " ".join(context.args) if context.args else "Mycoplasma"
    draft_id = f"draft_{int(datetime.now().timestamp())}"

    post_text = f"""{topic} - حالة افتراضية

في الـ Antibiotics & Microbiology، الـ Mycoplasma pneumonia بتيجي في الشباب والـ atypical pneumonia.

الأعراض: كحة جافة، حمى خفيفة، أعراض خارج الرئة زي الـ erythema multiforme أو الـ cold agglutinins.

العلاج: الـ Macrolides زي الـ Azithromycin أو الـ Tetracyclines.

دي حالة افتراضية للتوضيح فقط، مش نصيحة لمريض معين.

للاشتراك والاستفسار: {CONFIG['links']['support']}
القناة: {CONFIG['links']['channel']}"""

    DRAFTS[draft_id] = post_text

    keyboard = [
        [
            InlineKeyboardButton("✅ نشر الآن", callback_data=f"publish_{draft_id}"),
            InlineKeyboardButton("⏰ جدولة", callback_data=f"schedule_{draft_id}"),
        ],
        [InlineKeyboardButton("❌ رفض", callback_data=f"reject_{draft_id}")]
    ]
    await update.message.reply_text(
        f"مسودة جاهزة للمراجعة:\n\n{post_text}",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data.startswith("publish_"):
        draft_id = data.replace("publish_", "")
        if draft_id in DRAFTS:
            try:
                await context.bot.send_message(chat_id=CHANNEL_ID, text=DRAFTS[draft_id])
                STATS["posts_published"] += 1
                await query.edit_message_text("✅ تم النشر في القناة.")
            except Exception as e:
                await query.edit_message_text(f"فشل النشر: {e}")
            DRAFTS.pop(draft_id, None)

    elif data.startswith("schedule_"):
        draft_id = data.replace("schedule_", "")
        context.user_data["scheduling"] = draft_id
        await query.edit_message_text(
            "اكتب ميعاد النشر:\n`YYYY-MM-DD HH:MM`\nمثال: 2026-12-31 20:00",
            parse_mode="Markdown"
        )

    elif data.startswith("reject_"):
        DRAFTS.pop(data.replace("reject_", ""), None)
        await query.edit_message_text("❌ تم رفض المسودة.")

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if "scheduling" in context.user_data:
        draft_id = context.user_data.pop("scheduling")
        try:
            publish_time = datetime.strptime(update.message.text.strip(), "%Y-%m-%d %H:%M")
            if publish_time <= datetime.now():
                await update.message.reply_text("الميعاد لازم يكون في المستقبل.")
                return
            SCHEDULED_POSTS.append({
                "id": draft_id,
                "text": DRAFTS.pop(draft_id, ""),
                "time": publish_time,
                "published": False
            })
            await update.message.reply_text(f"✅ تم الجدولة في {publish_time}")
        except ValueError:
            await update.message.reply_text("صيغة غلط. استخدم: YYYY-MM-DD HH:MM")
        return

    # تتبع المهتمين في الخاص
    if update.effective_chat.type == "private":
        user = update.effective_user
        INTERESTED_USERS[user.id] = {
            "name": user.full_name,
            "last_contact": datetime.now(),
            "followed_up": False
        }
        # إشعار الأدمن لو فيه كلمة مهمة
        text = update.message.text or ""
        if any(word in text for word in ["شكوى", "مشكلة", "سعر", "فلوس", "اشتراك"]):
            await notify_admins(context, f"رسالة من {user.full_name}:\n{text[:200]}")

async def list_scheduled(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_admin(update, context):
        return
    if not SCHEDULED_POSTS:
        await update.message.reply_text("مفيش منشورات مجدولة.")
        return
    text = "المنشورات المجدولة:\n\n"
    for i, p in enumerate(SCHEDULED_POSTS, 1):
        status = "✅ منشور" if p["published"] else "⏳ قيد الانتظار"
        text += f"{i}. {p['time'].strftime('%Y-%m-%d %H:%M')} - {status}\n"
    await update.message.reply_text(text)

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_admin(update, context):
        return
    text = (
        f"📊 إحصائيات البوت:\n\n"
        f"الرسائل المعالجة: {STATS['messages']}\n"
        f"السبام المحذوف: {STATS['deleted_spam']}\n"
        f"المنشورات المنشورة: {STATS['posts_published']}\n"
        f"الاستطلاعات: {STATS['polls']}\n"
        f"المهتمين المسجلين: {len(INTERESTED_USERS)}"
    )
    await update.message.reply_text(text)

async def follow_up(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_admin(update, context):
        return
    name = " ".join(context.args) if context.args else "الزائر"
    msg = f"""يا {name}،
شكرًا لإنك استفسرت عن كورسات د. محمد صابر.

الكورسات بتغطي الباطنة والطوارئ والعناية المركزة بأسلوب كلينيكال عملي.

لو لسه مهتم، كلمنا على: {CONFIG['links']['support']}
القناة: {CONFIG['links']['channel']}
الجروب: {CONFIG['links']['group']}"""
    await update.message.reply_text(msg)

async def daily_poll(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_admin(update, context):
        return
    await context.bot.send_poll(
        chat_id=CHANNEL_ID,
        question="حالة افتراضية: مريض DKA، إيه أول خطوة؟",
        options=["IV Fluids", "Insulin bolus", "K+ replacement", "Bicarbonate"],
        is_anonymous=False
    )
    STATS["polls"] += 1
    await update.message.reply_text("تم إرسال الاستطلاع.")

# ========== المهام المجدولة ==========
async def check_scheduled(context: ContextTypes.DEFAULT_TYPE):
    now = datetime.now()
    for post in SCHEDULED_POSTS:
        if not post["published"] and post["time"] <= now:
            try:
                await context.bot.send_message(chat_id=CHANNEL_ID, text=post["text"])
                post["published"] = True
                STATS["posts_published"] += 1
            except Exception as e:
                logger.error(f"Publish failed: {e}")

async def send_followups(context: ContextTypes.DEFAULT_TYPE):
    now = datetime.now()
    for uid, data in list(INTERESTED_USERS.items()):
        if not data["followed_up"] and (now - data["last_contact"]).days >= 2:
            try:
                await context.bot.send_message(
                    chat_id=uid,
                    text=f"يا {data['name']}، لسه مهتم بكورسات د. محمد صابر؟\n"
                         f"كلمنا على: {CONFIG['links']['support']}"
                )
                data["followed_up"] = True
            except:
                pass

async def weekly_reminder(context: ContextTypes.DEFAULT_TYPE):
    for uid in list(INTERESTED_USERS.keys()):
        try:
            await context.bot.send_message(
                chat_id=uid,
                text="تذكير أسبوعي: كورسات د. محمد صابر في الباطنة والطوارئ والعناية المركزة.\n"
                     f"للتفاصيل: {CONFIG['links']['support']}"
            )
        except:
            pass

def main():
    if not TOKEN:
        raise ValueError("BOT_TOKEN مش موجود في .env")

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("post", generate_post))
    app.add_handler(CommandHandler("list_scheduled", list_scheduled))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CommandHandler("followup", follow_up))
    app.add_handler(CommandHandler("daily_poll", daily_poll))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND & filters.ChatType.GROUPS,
        moderate_message
    ))

    # مهام دورية
    jq = app.job_queue
    jq.run_repeating(check_scheduled, interval=60, first=10)
    jq.run_repeating(send_followups, interval=3600, first=30)  # كل ساعة
    jq.run_daily(weekly_reminder, time=datetime.strptime("10:00", "%H:%M").time())

    logger.info("البوت اشتغل")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()

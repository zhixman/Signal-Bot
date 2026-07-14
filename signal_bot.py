# ============================================================
#  signal_bot.py  —  ربات سیگنال‌دهی
# ============================================================

import logging
from datetime import datetime
from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, filters, ContextTypes
)
from config import SIGNAL_BOT_TOKEN, ADMIN_IDS
import database as db

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

# ── helpers ───────────────────────────────────────────────────

def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS or user_id in db.get_db_admins()


# ═══════════════════════════════════════════════════════════════
#  USER COMMANDS
# ═══════════════════════════════════════════════════════════════

async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    u = db.get_user(user.id)

    if u and u["status"] == "active":
        await update.message.reply_text(
            f"✅ سلام {user.first_name}!\n"
            f"عضویت شما تا *{u['expires_at'][:10]}* فعال است.\n"
            "سیگنال‌ها مستقیماً برای شما ارسال می‌شوند. 📈",
            parse_mode="Markdown"
        )
    elif u and u["status"] == "pending":
        await update.message.reply_text(
            "⏳ درخواست عضویت شما در حال بررسی است.\n"
            "لطفاً صبور باشید."
        )
    else:
        await update.message.reply_text(
            "⚠️ شما عضو فعال کانال سیگنال نیستید.\n"
            "برای عضویت به ربات عضویت مراجعه کنید."
        )


async def status(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    u = db.get_user(user.id)
    if not u:
        await update.message.reply_text("شما در سیستم ثبت نشده‌اید.")
        return

    status_fa = {
        "active": "✅ فعال",
        "pending": "⏳ در انتظار تایید",
        "expired": "❌ منقضی",
        "rejected": "🚫 رد شده"
    }.get(u["status"], u["status"])

    text = (
        f"👤 وضعیت عضویت شما:\n\n"
        f"نام: {u['full_name'] or '—'}\n"
        f"وضعیت: {status_fa}\n"
        f"پلن: {u['plan'] or '—'}\n"
        f"تاریخ انقضا: {(u['expires_at'] or '—')[:10]}"
    )
    await update.message.reply_text(text)


# ═══════════════════════════════════════════════════════════════
#  ADMIN — ارسال سیگنال
# ═══════════════════════════════════════════════════════════════

async def send_signal_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    ctx.user_data["awaiting_signal"] = True
    await update.message.reply_text(
        "📤 *ارسال سیگنال*\n\n"
        "پیام سیگنال خود را بنویسید (متن، عکس، فیلم — هر فرمتی).\n"
        "برای لغو /cancel بزنید.",
        parse_mode="Markdown"
    )


async def handle_signal_message(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """دریافت سیگنال از ادمین و ارسال به همه اعضای فعال"""
    if not is_admin(update.effective_user.id):
        return
    if not ctx.user_data.get("awaiting_signal"):
        return

    ctx.user_data.pop("awaiting_signal", None)

    active_users = db.get_active_users()
    if not active_users:
        await update.message.reply_text("⚠️ هیچ کاربر فعالی وجود ندارد.")
        return

    success = 0
    fail = 0

    for user in active_users:
        try:
            await update.message.copy(chat_id=user["user_id"])
            success += 1
        except Exception:
            fail += 1

    # ذخیره در دیتابیس
    content = update.message.text or update.message.caption or "[media]"
    db.save_signal(update.effective_user.id, content, success)

    await update.message.reply_text(
        f"✅ سیگنال ارسال شد!\n\n"
        f"📨 ارسال موفق: {success} نفر\n"
        f"❌ خطا: {fail} نفر"
    )


async def cancel_signal(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data.pop("awaiting_signal", None)
    await update.message.reply_text("❌ ارسال سیگنال لغو شد.")


# ═══════════════════════════════════════════════════════════════
#  ADMIN PANEL
# ═══════════════════════════════════════════════════════════════

async def admin_panel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return

    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("📤 ارسال سیگنال", callback_data="sig_send")],
        [InlineKeyboardButton("👥 کاربران فعال", callback_data="sig_active")],
        [InlineKeyboardButton("📋 آخرین سیگنال‌ها", callback_data="sig_history")],
        [InlineKeyboardButton("⏰ در حال انقضا", callback_data="sig_expiring")],
        [InlineKeyboardButton("👤 افزودن ادمین", callback_data="sig_addadmin")],
    ])
    await update.message.reply_text(
        "🔧 *پنل ادمین سیگنال*",
        parse_mode="Markdown",
        reply_markup=kb
    )


async def admin_panel_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if not is_admin(query.from_user.id):
        return

    data = query.data

    if data == "sig_send":
        ctx.user_data["awaiting_signal"] = True
        await query.message.reply_text(
            "📤 پیام سیگنال را ارسال کنید:"
        )

    elif data == "sig_active":
        users = db.get_active_users()
        if not users:
            await query.message.reply_text("هیچ کاربر فعالی وجود ندارد.")
            return
        lines = [f"👥 *کاربران فعال* ({len(users)} نفر):\n"]
        for u in users:
            name = u["full_name"] or u["first_name"] or str(u["user_id"])
            lines.append(f"• {name} — تا {(u['expires_at'] or '—')[:10]}")
        await query.message.reply_text("\n".join(lines), parse_mode="Markdown")

    elif data == "sig_history":
        signals = db.get_signals(10)
        if not signals:
            await query.message.reply_text("هیچ سیگنالی ثبت نشده.")
            return
        lines = ["📋 *آخرین ۱۰ سیگنال:*\n"]
        for s in signals:
            lines.append(
                f"📅 {s['sent_at'][:16]}\n"
                f"   {s['content'][:60]}{'...' if len(s['content']) > 60 else ''}\n"
                f"   👥 {s['recipient_count']} نفر\n"
            )
        await query.message.reply_text("\n".join(lines), parse_mode="Markdown")

    elif data == "sig_expiring":
        users = db.get_users_expiring_soon(3)
        if not users:
            await query.message.reply_text("✅ هیچ کاربری در ۳ روز آینده منقضی نمی‌شود.")
            return
        lines = ["⏰ *در حال انقضا (۳ روز آینده):*\n"]
        for u in users:
            name = u["full_name"] or str(u["user_id"])
            lines.append(f"• {name} — {(u['expires_at'] or '—')[:10]}")
        await query.message.reply_text("\n".join(lines), parse_mode="Markdown")

    elif data == "sig_addadmin":
        ctx.user_data["awaiting_add_admin"] = True
        await query.message.reply_text(
            "👤 آیدی عددی ادمین جدید را وارد کنید:\n(مثال: 123456789)"
        )


async def handle_add_admin(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not ctx.user_data.get("awaiting_add_admin"):
        return
    try:
        new_admin_id = int(update.message.text.strip())
        db.add_admin(new_admin_id, update.effective_user.id)
        ctx.user_data.pop("awaiting_add_admin", None)
        await update.message.reply_text(f"✅ ادمین {new_admin_id} اضافه شد.")
    except ValueError:
        await update.message.reply_text("⚠️ لطفاً یک عدد معتبر وارد کنید.")


# ═══════════════════════════════════════════════════════════════
#  JOB — بررسی انقضای عضویت (هر روز یک‌بار)
# ═══════════════════════════════════════════════════════════════

async def check_expiry(ctx: ContextTypes.DEFAULT_TYPE):
    """ارسال پیام تمدید به کاربران در حال انقضا"""
    # منقضی‌شده‌ها رو غیرفعال کن
    for u in db.get_expired_users():
        db.set_user_status(u["user_id"], "expired")
        try:
            await ctx.bot.send_message(
                chat_id=u["user_id"],
                text=(
                    "⚠️ *عضویت شما منقضی شد*\n\n"
                    "برای تمدید عضویت به ربات عضویت مراجعه کنید.\n"
                    "تا تمدید نکنید سیگنال‌ها دریافت نمی‌شود.",
                ),
                parse_mode="Markdown"
            )
        except Exception:
            pass

    # هشدار ۳ روز مانده
    for u in db.get_users_expiring_soon(3):
        try:
            await ctx.bot.send_message(
                chat_id=u["user_id"],
                text=(
                    f"⏰ *یادآوری تمدید عضویت*\n\n"
                    f"عضویت شما در تاریخ *{u['expires_at'][:10]}* به پایان می‌رسد.\n"
                    "برای تمدید همین حالا اقدام کنید تا در جریان سیگنال‌ها بمانید. 📈"
                ),
                parse_mode="Markdown"
            )
        except Exception:
            pass


# ═══════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════

def main():
    db.init_db()
    app = Application.builder().token(SIGNAL_BOT_TOKEN).build()

    # Commands
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("signal", send_signal_cmd))
    app.add_handler(CommandHandler("admin", admin_panel))
    app.add_handler(CommandHandler("cancel", cancel_signal))

    # Callbacks
    app.add_handler(CallbackQueryHandler(admin_panel_callback, pattern=r"^sig_"))

    # Message handlers — ترتیب اهمیت داره
    app.add_handler(MessageHandler(
        (filters.TEXT | filters.PHOTO | filters.VIDEO | filters.Document.ALL) & ~filters.COMMAND,
        lambda u, c: handle_add_admin(u, c) if c.user_data.get("awaiting_add_admin")
                     else handle_signal_message(u, c)
    ))

    # Job — هر روز ساعت ۸ صبح بررسی انقضا
    app.job_queue.run_daily(check_expiry, time=datetime.strptime("08:00", "%H:%M").time())

    print("✅ Signal bot started...")
    app.run_polling()


if __name__ == "__main__":
    main()
